from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from auctions.models import Auction, Bid, Car, Comment, WatchlistItem

User = get_user_model()


class Command(BaseCommand):
    help = "Seed demo users, cars, auctions, bids, and watchlist data for AutoBid frontend"

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING("Seeding demo data..."))

        # Users
        seller, _ = User.objects.get_or_create(
            email="seller@example.com",
            defaults={
                "username": "seller",
                "is_seller": True,
                "is_staff": False,
            },
        )
        seller.set_password("password123")
        seller.save()

        bidder, _ = User.objects.get_or_create(
            email="bidder@example.com",
            defaults={
                "username": "bidder",
                "is_seller": False,
                "is_staff": False,
            },
        )
        bidder.set_password("password123")
        bidder.save()

        admin, _ = User.objects.get_or_create(
            email="admin@example.com",
            defaults={
                "username": "admin",
                "is_seller": True,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        admin.set_password("password123")
        admin.save()

        self.stdout.write(self.style.SUCCESS("Created demo users: seller, bidder, admin (password: password123)"))

        # Cars & Auctions
        now = timezone.now()

        car1, _ = Car.objects.get_or_create(
            make="BMW",
            model="M3",
            year=2018,
            mileage=42000,
            seller=seller,
            defaults={
                "vin": "WBS8M9C56J5XXXXX1",
                "exterior_color": "Alpine White",
                "interior_color": "Black",
                "transmission": "automatic",
                "drivetrain": "rwd",
                "engine": "3.0L Turbo I6",
                "fuel_type": "gasoline",
                "title": "2018 BMW M3 Competition",
                "description": "Well-maintained M3 with competition package and tasteful mods.",
                "highlights": ["Competition Package", "Carbon roof", "Harmon Kardon audio"],
                "modifications": ["Stage 1 tune", "Aftermarket exhaust"],
                "known_flaws": ["Minor rock chips on front bumper"],
                "main_image": "https://picsum.photos/seed/bmw-m3/800/450",
                "gallery_images": [
                    "https://picsum.photos/seed/bmw-m3-1/800/450",
                    "https://picsum.photos/seed/bmw-m3-2/800/450",
                    "https://picsum.photos/seed/bmw-m3-3/800/450",
                ],
                "documents": [],
                "location": "Los Angeles, CA",
            },
        )

        auction1, _ = Auction.objects.get_or_create(
            car=car1,
            defaults={
                "start_time": now - timedelta(hours=1),
                "end_time": now + timedelta(hours=5),
                "duration": 1,
                "status": "live",
                "starting_bid": 40000,
                "reserve_price": 45000,
                "has_reserve": True,
                "reserve_met": False,
                "min_increment": 500,
                "current_bid": 41000,
                "bid_count": 0,
                "watch_count": 0,
            },
        )

        car2, _ = Car.objects.get_or_create(
            make="Tesla",
            model="Model 3 Performance",
            year=2021,
            mileage=12000,
            seller=seller,
            defaults={
                "vin": "5YJ3E1EA7MFXXXXX2",
                "exterior_color": "Midnight Silver",
                "interior_color": "White",
                "transmission": "automatic",
                "drivetrain": "awd",
                "engine": "Dual Motor Electric",
                "fuel_type": "electric",
                "title": "2021 Tesla Model 3 Performance",
                "description": "Low-mileage Performance Model 3 with full self-driving.",
                "highlights": ["Performance Package", "FSD", "21\" Uberturbine wheels"],
                "modifications": [],
                "known_flaws": [],
                "main_image": "https://picsum.photos/seed/tesla-m3p/800/450",
                "gallery_images": [
                    "https://picsum.photos/seed/tesla-m3p-1/800/450",
                    "https://picsum.photos/seed/tesla-m3p-2/800/450",
                ],
                "documents": [],
                "location": "San Francisco, CA",
            },
        )

        auction2, _ = Auction.objects.get_or_create(
            car=car2,
            defaults={
                "start_time": now + timedelta(hours=2),
                "end_time": now + timedelta(days=1),
                "duration": 1,
                "status": "upcoming",
                "starting_bid": 50000,
                "reserve_price": 55000,
                "has_reserve": True,
                "reserve_met": False,
                "min_increment": 1000,
                "current_bid": 0,
                "bid_count": 0,
                "watch_count": 0,
            },
        )

        self.stdout.write(self.style.SUCCESS("Created demo cars and auctions"))

        # Bids on the live auction
        Bid.objects.filter(auction=auction1).delete()
        bid1 = Bid.objects.create(auction=auction1, bidder=bidder, amount=41000)
        bid2 = Bid.objects.create(auction=auction1, bidder=bidder, amount=42000)
        auction1.current_bid = bid2.amount
        auction1.bid_count = 2
        auction1.highest_bidder = bidder
        auction1.save()

        self.stdout.write(self.style.SUCCESS(f"Created bids on auction {auction1.id}"))

        # Watchlist
        WatchlistItem.objects.filter(user=bidder).delete()
        WatchlistItem.objects.create(user=bidder, auction=auction1)
        WatchlistItem.objects.create(user=bidder, auction=auction2)
        auction1.watch_count = 1
        auction2.watch_count = 1
        auction1.save(update_fields=["watch_count"])
        auction2.save(update_fields=["watch_count"])

        # Comments
        Comment.objects.filter(auction=auction1).delete()
        c1 = Comment.objects.create(
            auction=auction1,
            user=bidder,
            content="Has the car ever been tracked?",
        )
        Comment.objects.create(
            auction=auction1,
            user=seller,
            content="Two track days, regular maintenance and fluid changes.",
            parent=c1,
        )

        self.stdout.write(self.style.SUCCESS("Created watchlist items and comments"))
        self.stdout.write(self.style.SUCCESS("Demo data seeding complete."))


