from __future__ import annotations

from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.utils import timezone


class AuctionConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.auction_id = self.scope["url_route"]["kwargs"]["auction_id"]
        self.room_group_name = f"auction_{self.auction_id}"
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        # Echo pings or ignore; main communication is server -> client
        if content.get("type") == "ping":
            await self.send_json({"type": "pong", "timestamp": timezone.now().isoformat()})

    async def bid_placed(self, event):
        await self.send_json(
            {
                "type": "bid_placed",
                "auction_id": int(self.auction_id),
                "data": event["data"],
                "timestamp": timezone.now().isoformat(),
            }
        )

    async def auction_ended(self, event):
        await self.send_json(
            {
                "type": "auction_ended",
                "auction_id": int(self.auction_id),
                "data": event["data"],
                "timestamp": timezone.now().isoformat(),
            }
        )


class NotificationsConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.user_group_name = "notifications"
        await self.channel_layer.group_add(self.user_group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.user_group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        if content.get("type") == "ping":
            await self.send_json({"type": "pong", "timestamp": timezone.now().isoformat()})

    async def notification(self, event):
        await self.send_json(
            {
                "type": event.get("event_type", "notification"),
                "data": event.get("data", {}),
                "timestamp": timezone.now().isoformat(),
            }
        )


