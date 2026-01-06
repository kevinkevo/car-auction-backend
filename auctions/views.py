from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.core.mail import send_mail
from django.db import models, transaction
from django.db.models import Avg, Count, Max, Min, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.permissions import IsAdminUser

from .models import Auction, Bid, Car, Comment, WatchlistItem
from .serializers import (
    AuctionCreateSerializer,
    AuctionSerializer,
    BidCreateSerializer,
    ContactSerializer,
    BidSerializer,
    CommentCreateSerializer,
    CommentSerializer,
    WatchlistCreateSerializer,
    WatchlistItemSerializer,
)


class IsAdminOrReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_staff)


class IsSellerOrAdmin(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_staff:
            return True
        car = getattr(obj, "car", obj)
        return getattr(car, "seller_id", None) == user.id


class AuctionViewSet(viewsets.ModelViewSet):
    queryset = Auction.objects.select_related("car", "car__seller", "highest_bidder")
    serializer_class = AuctionSerializer
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["status", "car__make", "car__transmission"]
    search_fields = ["car__make", "car__model", "car__title", "car__description"]
    ordering_fields = ["start_time", "end_time", "current_bid", "bid_count", "created_at"]
    ordering = ["-created_at"]

    def get_permissions(self):
        if self.action in ["create", "update", "partial_update", "destroy"]:
            return [permissions.IsAuthenticated(), IsSellerOrAdmin()]
        return super().get_permissions()

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    def create(self, request: Request, *args, **kwargs):
        """
        Create a new car + auction in one request.

        Only users with is_seller or is_staff can create auctions.
        """
        user = request.user
        if not user.is_authenticated or (not user.is_staff and not getattr(user, "is_seller", False)):
            return Response(
                {"detail": "Only sellers or staff can create auctions."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = AuctionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        car_data = data["car"]
        duration = data["duration"]
        starting_bid = data["startingBid"]
        reserve_price = data.get("reservePrice")
        min_increment = data["minIncrement"]
        start_time = data.get("startTime") or timezone.now()
        end_time = start_time + timedelta(days=duration)

        with transaction.atomic():
            car = Car.objects.create(
                seller=user,
                make=car_data["make"],
                model=car_data["model"],
                year=car_data["year"],
                mileage=car_data["mileage"],
                vin=car_data.get("vin", ""),
                exterior_color=car_data["exteriorColor"],
                interior_color=car_data.get("interiorColor", ""),
                transmission=car_data["transmission"],
                drivetrain=car_data["drivetrain"],
                engine=car_data["engine"],
                fuel_type=car_data["fuelType"],
                title=car_data["title"],
                description=car_data["description"],
                highlights=car_data.get("highlights", []),
                modifications=car_data.get("modifications", []),
                known_flaws=car_data.get("knownFlaws", []),
                main_image=car_data["mainImage"],
                gallery_images=car_data.get("galleryImages", []),
                documents=car_data.get("documents", []),
                location=car_data["location"],
            )

            auction = Auction.objects.create(
                car=car,
                start_time=start_time,
                end_time=end_time,
                duration=duration,
                status="upcoming" if start_time > timezone.now() else "live",
                starting_bid=starting_bid,
                reserve_price=reserve_price,
                has_reserve=reserve_price is not None,
                reserve_met=False,
                min_increment=min_increment,
                current_bid=starting_bid,
                bid_count=0,
                watch_count=0,
            )

        read_serializer = self.get_serializer(auction)
        return Response(read_serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminUser])
    def approve(self, request, pk=None):
        """
        Admin approves a pending auction. Transitions:
        - If start_time <= now -> set status to "live"
        - If start_time > now -> set status to "upcoming"
        """
        auction = self.get_object()
        if auction.status != "pending":
            return Response({"detail": "Auction is not pending approval."}, status=status.HTTP_400_BAD_REQUEST)

        now = timezone.now()
        if auction.start_time <= now:
            auction.status = "live"
        else:
            auction.status = "upcoming"
        auction.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(auction).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminUser])
    def set_status(self, request, pk=None):
        """
        Admin may force-set status (e.g., mark as 'sold'). Useful for admin overrides.
        payload: { "status": "sold" }
        """
        auction = self.get_object()
        new_status = request.data.get("status")
        if new_status not in dict(Auction.STATUS_CHOICES):
            return Response({"detail": "Invalid status."}, status=status.HTTP_400_BAD_REQUEST)
        auction.status = new_status
        auction.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(auction).data, status=status.HTTP_200_OK)

class BidViewSet(viewsets.GenericViewSet, mixins.ListModelMixin):
    serializer_class = BidSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        auction_id = self.kwargs["auction_pk"]
        return Bid.objects.filter(auction_id=auction_id).select_related("bidder")

    def list(self, request: Request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @action(detail=False, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def place(self, request: Request, auction_pk: int | str = None):
        auction = get_object_or_404(Auction, pk=auction_pk)
        serializer = BidCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        amount: Decimal = serializer.validated_data["amount"]

        with transaction.atomic():
            auction = Auction.objects.select_for_update().get(pk=auction.pk)
            min_required = max(auction.starting_bid, auction.current_bid + auction.min_increment)
            if amount < min_required:
                return Response(
                    {"detail": f"Bid must be at least {min_required}."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            bid = Bid.objects.create(
                auction=auction,
                bidder=request.user,
                amount=amount,
            )
            auction.current_bid = amount
            auction.bid_count += 1
            auction.highest_bidder = request.user
            if auction.has_reserve and auction.reserve_price and amount >= auction.reserve_price:
                auction.reserve_met = True
            auction.save()

        payload = BidSerializer(bid).data
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            f"auction_{auction.pk}",
            {
                "type": "bid_placed",
                "data": {
                    "bid": payload,
                    "currentBid": float(auction.current_bid),
                    "bidCount": auction.bid_count,
                },
            },
        )

        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def quick_bid(self, request: Request, auction_pk: int | str = None):
        """
        Quick bid endpoint that automatically places a bid at the minimum required amount.
        Calculates: max(starting_bid, current_bid + min_increment)
        """
        auction = get_object_or_404(Auction, pk=auction_pk)

        # Check if auction is still active
        if auction.status not in ["live", "ending_soon"]:
            return Response(
                {"detail": "Auction is not currently active."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            auction = Auction.objects.select_for_update().get(pk=auction.pk)
            
            # Calculate minimum required bid
            min_required = max(auction.starting_bid, auction.current_bid + auction.min_increment)
            
            # Check if user is already the highest bidder
            if auction.highest_bidder_id == request.user.id:
                return Response(
                    {"detail": "You are already the highest bidder."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Create bid with minimum required amount
            bid = Bid.objects.create(
                auction=auction,
                bidder=request.user,
                amount=min_required,
            )
            
            auction.current_bid = min_required
            auction.bid_count += 1
            auction.highest_bidder = request.user
            
            # Check if reserve is met
            if auction.has_reserve and auction.reserve_price and min_required >= auction.reserve_price:
                auction.reserve_met = True
            
            auction.save()

        payload = BidSerializer(bid).data
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            f"auction_{auction.pk}",
            {
                "type": "bid_placed",
                "data": {
                    "bid": payload,
                    "currentBid": float(auction.current_bid),
                    "bidCount": auction.bid_count,
                },
            },
        )

        return Response(payload, status=status.HTTP_201_CREATED)


class WatchlistViewSet(viewsets.ModelViewSet):
    serializer_class = WatchlistItemSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return WatchlistItem.objects.filter(user=self.request.user).select_related(
            "auction", "auction__car"
        )

    def create(self, request: Request, *args, **kwargs):
        data_serializer = WatchlistCreateSerializer(data=request.data)
        data_serializer.is_valid(raise_exception=True)
        auction_id = data_serializer.validated_data["auction_id"]
        auction = get_object_or_404(Auction, pk=auction_id)
        item, created = WatchlistItem.objects.get_or_create(user=request.user, auction=auction)
        if created:
            Auction.objects.filter(pk=auction.pk).update(watch_count=models.F("watch_count") + 1)
        serializer = self.get_serializer(item)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def destroy(self, request: Request, *args, **kwargs):
        """Override destroy to decrement watch_count when removing from watchlist."""
        instance = self.get_object()
        auction_id = instance.auction_id
        response = super().destroy(request, *args, **kwargs)
        # Decrement watch_count after deletion (ensure it doesn't go below 0)
        Auction.objects.filter(pk=auction_id, watch_count__gt=0).update(
            watch_count=models.F("watch_count") - 1
        )
        return response

    @action(detail=False, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def toggle(self, request: Request):
        """
        Toggle watchlist status for an auction.
        Accepts { auction_id } in request body.
        Returns { isWatched: bool, watchlistItem: {...} | null }
        """
        data_serializer = WatchlistCreateSerializer(data=request.data)
        data_serializer.is_valid(raise_exception=True)
        auction_id = data_serializer.validated_data["auction_id"]
        auction = get_object_or_404(Auction, pk=auction_id)

        try:
            item = WatchlistItem.objects.get(user=request.user, auction=auction)
            # Remove from watchlist
            item.delete()
            # Decrement watch_count (ensure it doesn't go below 0)
            Auction.objects.filter(pk=auction.pk, watch_count__gt=0).update(
                watch_count=models.F("watch_count") - 1
            )
            return Response({"isWatched": False, "watchlistItem": None}, status=status.HTTP_200_OK)
        except WatchlistItem.DoesNotExist:
            # Add to watchlist
            item = WatchlistItem.objects.create(user=request.user, auction=auction)
            Auction.objects.filter(pk=auction.pk).update(
                watch_count=models.F("watch_count") + 1
            )
            serializer = self.get_serializer(item)
            return Response(
                {"isWatched": True, "watchlistItem": serializer.data},
                status=status.HTTP_201_CREATED,
            )


class CommentViewSet(viewsets.ModelViewSet):
    serializer_class = CommentSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        auction_id = self.kwargs["auction_pk"]
        return Comment.objects.filter(auction_id=auction_id, parent__isnull=True).select_related(
            "user"
        )

    def create(self, request: Request, *args, **kwargs):
        auction_id = self.kwargs["auction_pk"]
        auction = get_object_or_404(Auction, pk=auction_id)
        serializer = CommentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        parent_id = serializer.validated_data.get("parent_id")
        parent = Comment.objects.filter(pk=parent_id).first() if parent_id else None
        comment = Comment.objects.create(
            auction=auction,
            user=request.user,
            content=serializer.validated_data["content"],
            parent=parent,
        )
        return Response(CommentSerializer(comment).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([permissions.IsAdminUser])
def admin_stats(request: Request):
    return Response(
        {
            "users": request.user.__class__.objects.count(),
            "auctions": Auction.objects.count(),
            "live_auctions": Auction.objects.filter(status="live").count(),
            "bids": Bid.objects.count(),
        }
    )


@api_view(["GET"])
@permission_classes([permissions.IsAdminUser])
def admin_reports(request: Request):
    """
    Comprehensive analytics and reports for admin dashboard.
    Returns detailed metrics about auctions, sales, users, and bids.
    """
    User = request.user.__class__
    now = timezone.now()
    thirty_days_ago = now - timedelta(days=30)
    seven_days_ago = now - timedelta(days=7)

    # User Statistics
    total_users = User.objects.count()
    sellers = User.objects.filter(is_seller=True).count()
    staff = User.objects.filter(is_staff=True).count()
    new_users_30d = User.objects.filter(date_joined__gte=thirty_days_ago).count()
    new_users_7d = User.objects.filter(date_joined__gte=seven_days_ago).count()

    # Auction Statistics
    total_auctions = Auction.objects.count()
    auctions_by_status = (
        Auction.objects.values("status")
        .annotate(count=Count("id"))
        .order_by("status")
    )
    status_counts = {item["status"]: item["count"] for item in auctions_by_status}

    # Sales Statistics
    sold_auctions = Auction.objects.filter(status="sold")
    total_sold = sold_auctions.count()
    total_revenue = sold_auctions.aggregate(
        total=Sum("current_bid")
    )["total"] or Decimal("0")
    avg_sale_price = (
        sold_auctions.aggregate(avg=Avg("current_bid"))["avg"] or Decimal("0")
    )
    highest_sale = (
        sold_auctions.aggregate(max=Max("current_bid"))["max"] or Decimal("0")
    )

    # Recent Sales (last 30 days)
    recent_sales = sold_auctions.filter(
        updated_at__gte=thirty_days_ago
    ).aggregate(total=Sum("current_bid"))["total"] or Decimal("0")

    # Bid Statistics
    total_bids = Bid.objects.count()
    avg_bid_amount = Bid.objects.aggregate(avg=Avg("amount"))["avg"] or Decimal("0")
    highest_bid = Bid.objects.aggregate(max=Max("amount"))["max"] or Decimal("0")
    bids_30d = Bid.objects.filter(created_at__gte=thirty_days_ago).count()
    bids_7d = Bid.objects.filter(created_at__gte=seven_days_ago).count()

    # Auction Activity
    auctions_created_30d = Auction.objects.filter(
        created_at__gte=thirty_days_ago
    ).count()
    auctions_created_7d = Auction.objects.filter(
        created_at__gte=seven_days_ago
    ).count()

    # Popular Makes
    popular_makes = (
        Car.objects.values("make")
        .annotate(count=Count("id"), total_revenue=Sum("auction__current_bid"))
        .filter(auction__status="sold")
        .order_by("-count")[:10]
    )

    # Conversion Rate
    ended_auctions = Auction.objects.filter(
        status__in=["sold", "ended", "reserve_not_met"]
    ).count()
    conversion_rate = (
        (total_sold / ended_auctions * 100) if ended_auctions > 0 else 0
    )

    # Average Auction Duration
    completed_auctions = Auction.objects.filter(
        status__in=["sold", "ended"]
    ).exclude(start_time=None, end_time=None)
    avg_duration_days = None
    if completed_auctions.exists():
        durations = [
            (a.end_time - a.start_time).days for a in completed_auctions if a.end_time and a.start_time
        ]
        if durations:
            avg_duration_days = sum(durations) / len(durations)

    # Watchlist Statistics
    # Use the existing watch_count field directly since it's already maintained
    avg_watchlist_per_auction = (
        Auction.objects.aggregate(avg=Avg("watch_count"))["avg"] or 0
    )

    # Time-based data (last 7 days)
    daily_auctions = []
    daily_bids = []
    daily_revenue = []
    for i in range(7):
        date = now - timedelta(days=6 - i)
        day_start = date.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)

        daily_auctions.append(
            {
                "date": day_start.date().isoformat(),
                "count": Auction.objects.filter(
                    created_at__gte=day_start, created_at__lt=day_end
                ).count(),
            }
        )

        daily_bids.append(
            {
                "date": day_start.date().isoformat(),
                "count": Bid.objects.filter(
                    created_at__gte=day_start, created_at__lt=day_end
                ).count(),
            }
        )

        daily_revenue.append(
            {
                "date": day_start.date().isoformat(),
                "amount": float(
                    sold_auctions.filter(
                        updated_at__gte=day_start, updated_at__lt=day_end
                    ).aggregate(total=Sum("current_bid"))["total"]
                    or Decimal("0")
                ),
            }
        )

    return Response(
        {
            "users": {
                "total": total_users,
                "sellers": sellers,
                "staff": staff,
                "newUsers30d": new_users_30d,
                "newUsers7d": new_users_7d,
            },
            "auctions": {
                "total": total_auctions,
                "byStatus": status_counts,
                "created30d": auctions_created_30d,
                "created7d": auctions_created_7d,
            },
            "sales": {
                "totalSold": total_sold,
                "totalRevenue": float(total_revenue),
                "avgSalePrice": float(avg_sale_price),
                "highestSale": float(highest_sale),
                "recentSales30d": float(recent_sales),
                "conversionRate": round(conversion_rate, 2),
            },
            "bids": {
                "total": total_bids,
                "avgAmount": float(avg_bid_amount),
                "highestBid": float(highest_bid),
                "bids30d": bids_30d,
                "bids7d": bids_7d,
            },
            "popularMakes": [
                {
                    "make": item["make"],
                    "count": item["count"],
                    "revenue": float(item["total_revenue"] or 0),
                }
                for item in popular_makes
            ],
            "metrics": {
                "avgAuctionDurationDays": round(avg_duration_days, 1)
                if avg_duration_days
                else None,
                "avgWatchlistPerAuction": round(avg_watchlist_per_auction, 1),
            },
            "timeSeries": {
                "dailyAuctions": daily_auctions,
                "dailyBids": daily_bids,
                "dailyRevenue": daily_revenue,
            },
        }
    )


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def my_bids(request: Request):
    """
    Return all bids placed by the current user, newest first.
    """
    bids = (
        Bid.objects.filter(bidder=request.user)
        .select_related("auction", "auction__car")
        .order_by("-created_at")
    )
    serializer = BidSerializer(bids, many=True)
    return Response(serializer.data)


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def contact(request: Request):
    """
    Contact form endpoint. Sends email to admin.
    Accepts: { name, email, subject, message }
    """
    serializer = ContactSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    
    name = serializer.validated_data["name"]
    email = serializer.validated_data["email"]
    subject = serializer.validated_data["subject"]
    message = serializer.validated_data["message"]
    
    # Email to admin
    admin_email = settings.EMAIL_HOST_USER or settings.DEFAULT_FROM_EMAIL
    email_subject = f"[AutoBid Contact] {subject}"
    
    email_body = f"""
New contact form submission from AutoBid:

Name: {name}
Email: {email}
Subject: {subject}

Message:
{message}

---
This email was sent from the AutoBid contact form.
"""
    
    try:
        send_mail(
            subject=email_subject,
            message=email_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[admin_email],
            fail_silently=False,
        )
        
        return Response(
            {"detail": "Your message has been sent successfully. We'll get back to you soon!"},
            status=status.HTTP_200_OK,
        )
    except Exception as e:
        return Response(
            {"detail": "Failed to send message. Please try again later."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


