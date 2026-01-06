from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

User = settings.AUTH_USER_MODEL


class Car(models.Model):
    TRANSMISSION_CHOICES = [
        ("automatic", "Automatic"),
        ("manual", "Manual"),
    ]
    DRIVETRAIN_CHOICES = [
        ("fwd", "FWD"),
        ("rwd", "RWD"),
        ("awd", "AWD"),
        ("4wd", "4WD"),
    ]
    FUEL_CHOICES = [
        ("gasoline", "Gasoline"),
        ("diesel", "Diesel"),
        ("electric", "Electric"),
        ("hybrid", "Hybrid"),
    ]

    seller = models.ForeignKey(User, related_name="cars", on_delete=models.CASCADE)
    make = models.CharField(max_length=100)
    model = models.CharField(max_length=100)
    year = models.PositiveIntegerField()
    mileage = models.PositiveIntegerField()
    vin = models.CharField(max_length=64, blank=True)
    exterior_color = models.CharField(max_length=100)
    interior_color = models.CharField(max_length=100, blank=True)
    transmission = models.CharField(max_length=16, choices=TRANSMISSION_CHOICES)
    drivetrain = models.CharField(max_length=8, choices=DRIVETRAIN_CHOICES)
    engine = models.CharField(max_length=100)
    fuel_type = models.CharField(max_length=16, choices=FUEL_CHOICES)
    title = models.CharField(max_length=255)
    description = models.TextField()
    highlights = models.JSONField(default=list, blank=True)
    modifications = models.JSONField(default=list, blank=True)
    known_flaws = models.JSONField(default=list, blank=True)
    main_image = models.URLField()
    gallery_images = models.JSONField(default=list, blank=True)
    documents = models.JSONField(default=list, blank=True)
    location = models.CharField(max_length=255)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.year} {self.make} {self.model}"


class Auction(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending Approval"),
        ("upcoming", "Upcoming"),
        ("live", "Live"),
        ("ending_soon", "Ending Soon"),
        ("ended", "Ended"),
        ("sold", "Sold"),
        ("reserve_not_met", "Reserve Not Met"),
    ]

    DURATION_CHOICES = [
        (1, "1 day"),
        (3, "3 days"),
        (5, "5 days"),
        (7, "7 days"),
        (10, "10 days"),
        (14, "14 days"),
    ]

    car = models.OneToOneField(Car, related_name="auction", on_delete=models.CASCADE)
    start_time = models.DateTimeField(default=timezone.now)
    end_time = models.DateTimeField()
    duration = models.PositiveSmallIntegerField(choices=DURATION_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="upcoming")
    starting_bid = models.DecimalField(max_digits=12, decimal_places=2)
    reserve_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    has_reserve = models.BooleanField(default=False)
    reserve_met = models.BooleanField(default=False)
    min_increment = models.DecimalField(max_digits=12, decimal_places=2, default=100.0)

    current_bid = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    bid_count = models.PositiveIntegerField(default=0)
    highest_bidder = models.ForeignKey(
        User, related_name="won_auctions", on_delete=models.SET_NULL, null=True, blank=True
    )
    watch_count = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Auction #{self.pk} - {self.car}"

    def refresh_status(self, now=None) -> str:
        """
        Determine correct status based on times and reserve/sold flags.
        Returns the new status (may be same as current).
        Note: this does not save by default; caller decides whether to save.
        """
        now = now or timezone.now()

        # If explicitly sold or reserve not met, keep that status
        if self.status == "sold" or self.status == "reserve_not_met":
            return self.status

        # If auction was pending (awaiting admin) keep pending
        if self.status == "pending":
            return "pending"

        # If end_time already passed -> ended
        if self.end_time <= now:
            return "ended"

        # If auction hasn't started yet
        if self.start_time > now:
            return "upcoming"

        # Auction is live timeframe: decide if ending_soon or live
        total_seconds = (self.end_time - self.start_time).total_seconds()
        remaining_seconds = (self.end_time - now).total_seconds()

        # Avoid division by zero
        if total_seconds <= 0:
            return "ended" if remaining_seconds <= 0 else "live"

        # Ending soon when remaining <= 1/4 of total duration
        if remaining_seconds <= (total_seconds / 4):
            return "ending_soon"

        return "live"

    def apply_refresh_status(self, now=None, save=False) -> str:
        new_status = self.refresh_status(now=now)
        if new_status != self.status:
            self.status = new_status
            if save:
                self.save(update_fields=["status", "updated_at"])
        return new_status

    # Optionally: don't automatically call refresh in save() to avoid surprising writes,
    # but you can enable it if you want immediate evaluation on every save:
    # def save(self, *args, **kwargs):
    #     self.apply_refresh_status()
    #     super().save(*args, **kwargs)


class Bid(models.Model):
    auction = models.ForeignKey(Auction, related_name="bids", on_delete=models.CASCADE)
    bidder = models.ForeignKey(User, related_name="bids", on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Bid {self.amount} on {self.auction_id} by {self.bidder_id}"


class WatchlistItem(models.Model):
    user = models.ForeignKey(User, related_name="watchlist_items", on_delete=models.CASCADE)
    auction = models.ForeignKey(Auction, related_name="watched_by", on_delete=models.CASCADE)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "auction")
        ordering = ["-added_at"]

    def __str__(self) -> str:
        return f"{self.user_id} watching {self.auction_id}"


class Comment(models.Model):
    auction = models.ForeignKey(Auction, related_name="comments", on_delete=models.CASCADE)
    user = models.ForeignKey(User, related_name="comments", on_delete=models.CASCADE)
    content = models.TextField()
    parent = models.ForeignKey(
        "self", null=True, blank=True, related_name="replies", on_delete=models.CASCADE
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Comment {self.pk} on auction {self.auction_id}"


