from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Auction, Bid, Car, Comment, WatchlistItem

User = get_user_model()


class SimpleUserSerializer(serializers.ModelSerializer):
    username = serializers.CharField()

    class Meta:
        model = User
        fields = ["id", "username"]


class AvatarUserSerializer(serializers.ModelSerializer):
    username = serializers.CharField()
    avatar = serializers.URLField(allow_blank=True)

    class Meta:
        model = User
        fields = ["id", "username", "avatar", "is_seller"]


class CarSerializer(serializers.ModelSerializer):
    """
    Car representation with camelCase fields to match frontend types.
    """

    exteriorColor = serializers.CharField(source="exterior_color")
    interiorColor = serializers.CharField(source="interior_color", allow_blank=True, required=False)
    fuelType = serializers.CharField(source="fuel_type")
    mainImage = serializers.URLField(source="main_image")
    galleryImages = serializers.ListField(source="gallery_images", child=serializers.CharField())
    documents = serializers.ListField(child=serializers.CharField(), required=False)
    knownFlaws = serializers.ListField(source="known_flaws", child=serializers.CharField(), required=False)
    seller = SimpleUserSerializer(read_only=True)

    class Meta:
        model = Car
        fields = [
            "id",
            "make",
            "model",
            "year",
            "mileage",
            "vin",
            "exteriorColor",
            "interiorColor",
            "transmission",
            "drivetrain",
            "engine",
            "fuelType",
            "title",
            "description",
            "highlights",
            "modifications",
            "knownFlaws",
            "mainImage",
            "galleryImages",
            "documents",
            "location",
            "seller",
        ]


class AuctionSerializer(serializers.ModelSerializer):
    car = CarSerializer()
    duration = serializers.IntegerField()
    status = serializers.CharField()
    startingBid = serializers.DecimalField(source="starting_bid", max_digits=12, decimal_places=2)
    reservePrice = serializers.DecimalField(
        source="reserve_price", max_digits=12, decimal_places=2, required=False, allow_null=True
    )
    hasReserve = serializers.BooleanField(source="has_reserve")
    reserveMet = serializers.BooleanField(source="reserve_met")
    currentBid = serializers.DecimalField(source="current_bid", max_digits=12, decimal_places=2)
    bidCount = serializers.IntegerField(source="bid_count")
    minIncrement = serializers.DecimalField(source="min_increment", max_digits=12, decimal_places=2)
    highestBidder = SimpleUserSerializer(read_only=True)
    watchCount = serializers.IntegerField(source="watch_count")
    isWatched = serializers.SerializerMethodField()
    startTime = serializers.DateTimeField(source="start_time")
    endTime = serializers.DateTimeField(source="end_time")
    createdAt = serializers.DateTimeField(source="created_at")
    updatedAt = serializers.DateTimeField(source="updated_at")

    class Meta:
        model = Auction
        fields = [
            "id",
            "car",
            "startTime",
            "endTime",
            "duration",
            "status",
            "startingBid",
            "reservePrice",
            "hasReserve",
            "reserveMet",
            "currentBid",
            "bidCount",
            "minIncrement",
            "highestBidder",
            "watchCount",
            "isWatched",
            "createdAt",
            "updatedAt",
        ]

    def get_isWatched(self, obj: Auction) -> bool:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        return WatchlistItem.objects.filter(user=user, auction=obj).exists()


class AuctionCreateSerializer(serializers.Serializer):
    """
    Serializer for creating an auction + car in a single request.

    Expected payload (camelCase matching frontend types):

    {
      "car": {
        "make": "BMW",
        "model": "M3",
        "year": 2018,
        "mileage": 42000,
        "vin": "WBS...",
        "exteriorColor": "Alpine White",
        "interiorColor": "Black",
        "transmission": "automatic",
        "drivetrain": "rwd",
        "engine": "3.0L Turbo I6",
        "fuelType": "gasoline",
        "title": "2018 BMW M3 Competition",
        "description": "...",
        "highlights": [],
        "modifications": [],
        "knownFlaws": [],
        "mainImage": "https://...",
        "galleryImages": [],
        "documents": [],
        "location": "Los Angeles, CA"
      },
      "duration": 7,
      "startingBid": 40000,
      "reservePrice": 45000,
      "minIncrement": 500,
      "startTime": "2025-01-01T10:00:00Z"   // optional
    }
    """

    car = serializers.DictField()
    duration = serializers.IntegerField()
    startingBid = serializers.DecimalField(max_digits=12, decimal_places=2)
    reservePrice = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True
    )
    minIncrement = serializers.DecimalField(max_digits=12, decimal_places=2)
    startTime = serializers.DateTimeField(required=False)

    def validate_duration(self, value: int) -> int:
        allowed = {1, 3, 5, 7, 10, 14}
        if value not in allowed:
            raise serializers.ValidationError(f"Duration must be one of {sorted(allowed)} days.")
        return value

    def validate_car(self, value: dict) -> dict:
        required_fields = [
            "make",
            "model",
            "year",
            "mileage",
            "exteriorColor",
            "transmission",
            "drivetrain",
            "engine",
            "fuelType",
            "title",
            "description",
            "mainImage",
            "location",
        ]
        missing = [f for f in required_fields if f not in value]
        if missing:
            raise serializers.ValidationError(f"Missing required car fields: {', '.join(missing)}")
        return value


class BidSerializer(serializers.ModelSerializer):
    auctionId = serializers.IntegerField(source="auction_id", read_only=True)
    bidder = AvatarUserSerializer(read_only=True)
    isWinning = serializers.SerializerMethodField()
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = Bid
        fields = ["id", "auctionId", "bidder", "amount", "isWinning", "createdAt"]

    def get_isWinning(self, obj: Bid) -> bool:
        auction = obj.auction
        return auction.current_bid == obj.amount and auction.highest_bidder_id == obj.bidder_id


class BidCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)


class WatchlistItemSerializer(serializers.ModelSerializer):
    auction = AuctionSerializer(read_only=True)
    addedAt = serializers.DateTimeField(source="added_at", read_only=True)

    class Meta:
        model = WatchlistItem
        fields = ["id", "auction", "addedAt"]


class WatchlistCreateSerializer(serializers.Serializer):
    # Accept both snake_case and camelCase payloads from the frontend
    auction_id = serializers.IntegerField(required=False)
    auctionId = serializers.IntegerField(required=False)

    def validate(self, attrs):
        auction_id = attrs.get("auction_id") or attrs.get("auctionId")
        if auction_id is None:
            raise serializers.ValidationError("auction_id is required.")
        attrs["auction_id"] = auction_id
        return attrs


class CommentSerializer(serializers.ModelSerializer):
    auctionId = serializers.IntegerField(source="auction_id", read_only=True)
    user = AvatarUserSerializer(read_only=True)
    parentId = serializers.IntegerField(source="parent_id", allow_null=True, required=False)
    replies = serializers.SerializerMethodField()
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = Comment
        fields = ["id", "auctionId", "user", "content", "parentId", "replies", "createdAt"]

    def get_replies(self, obj: Comment):
        return CommentSerializer(obj.replies.all(), many=True).data


class CommentCreateSerializer(serializers.Serializer):
    content = serializers.CharField()
    parent_id = serializers.IntegerField(required=False)


class ContactSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    email = serializers.EmailField()
    subject = serializers.CharField(max_length=255)
    message = serializers.CharField()


