from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AuctionViewSet,
    BidViewSet,
    CommentViewSet,
    WatchlistViewSet,
    admin_stats,
    admin_reports,
    contact,
    my_bids,
)

router = DefaultRouter()
router.register(r"auctions", AuctionViewSet, basename="auction")
router.register(r"watchlist", WatchlistViewSet, basename="watchlist")

urlpatterns = [
    path("", include(router.urls)),
    path("admin/stats/", admin_stats, name="admin-stats"),
    path("admin/reports/", admin_reports, name="admin-reports"),
    path("my-bids/", my_bids, name="my-bids"),
    path("contact/", contact, name="contact"),
    path(
        "auctions/<int:auction_pk>/bids/",
        BidViewSet.as_view({"get": "list", "post": "place"}),
        name="auction-bids",
    ),
    path(
        "auctions/<int:auction_pk>/comments/",
        CommentViewSet.as_view({"get": "list", "post": "create"}),
        name="auction-comments",
    ),
]


