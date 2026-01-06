## AutoBid Backend - Django API & WebSocket Server

A production-ready Django backend for the AutoBid car auction platform.  
Designed to integrate directly with the existing React/Vite frontend.

### Tech Stack

- **Django 5** + **Django REST Framework**
- **Custom User Model** (email login, `isStaff`, `isSeller`)
- **JWT Auth** via `djangorestframework-simplejwt` (access + refresh, blacklist)
- **Django Channels 4** + **channels-redis** for WebSockets
- **CORS** via `django-cors-headers`
- **Filtering & search** via `django-filter`

### Project Structure (key parts)

- `config/` – Django project, settings, ASGI/WSGI, URL routing
- `accounts/` – Custom user model and auth API
- `auctions/` – Car, Auction, Bid, Watchlist, Comment models + APIs + WebSocket consumers

### Installation

```bash
cd /home/mrhacker/Desktop/backend
python -m venv venv
source venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt
```

### Environment

Create a `.env` file in the backend root:

```env
DJANGO_SECRET_KEY=change-me-in-production
DJANGO_DEBUG=true
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

FRONTEND_ORIGIN=http://localhost:8080

# SQLite by default; for Postgres override:
# DB_ENGINE=django.db.backends.postgresql
# DB_NAME=autobid
# DB_USER=autobid
# DB_PASSWORD=yourpassword
# DB_HOST=localhost
# DB_PORT=5432

REDIS_HOST=127.0.0.1
REDIS_PORT=6379

JWT_ACCESS_MINUTES=15
JWT_REFRESH_DAYS=7
```

### Database & Migrations

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
```

### Running the Dev Server

This runs HTTP + WebSocket (Channels) via ASGI:

```bash
python manage.py runserver 0.0.0.0:8000
```

### API Overview (matches frontend expectations)

Base URL: `http://localhost:8000/api`

#### Auth

- `POST /api/auth/register/` – `{ email, username, password } -> { user }`
- `POST /api/auth/login/` – `{ email, password } -> { access, refresh, user }`
- `POST /api/auth/token/refresh/` – `{ refresh } -> { access }`
- `POST /api/auth/logout/` – `{ refresh } -> {}`
- `GET  /api/auth/me/` – current user
- `GET  /api/auth/google/` – **placeholder redirect** back to frontend (`?status=not_configured`)

#### Auctions

- `GET    /api/auctions/`
- `GET    /api/auctions/<id>/`
- `POST   /api/auctions/` (seller/admin)
- `PATCH  /api/auctions/<id>/`
- `DELETE /api/auctions/<id>/` (admin)

Filters supported (query params): `status`, `car__make`, `car__transmission`, `search`, `ordering`, `page`.

#### Bids

- `GET  /api/auctions/<id>/bids/`
- `POST /api/auctions/<id>/bids/` – `{ amount }`

Returns the created bid with camelCase fields plus WebSocket broadcast.

#### Watchlist

- `GET    /api/watchlist/`
- `POST   /api/watchlist/` – `{ auction_id }`
- `DELETE /api/watchlist/<id>/` – default `ModelViewSet` delete

#### Comments

- `GET  /api/auctions/<id>/comments/`
- `POST /api/auctions/<id>/comments/` – `{ content, parent_id? }`

#### Admin Stats

- `GET /api/admin/stats/` – basic dashboard stats (admin-only)

### WebSockets

Base WS URL (for frontend `.env`):

```env
VITE_WS_BASE_URL=ws://localhost:8000/ws
```

Endpoints:

- `ws://localhost:8000/ws/auctions/<auction_id>/`
- `ws://localhost:8000/ws/notifications/`

Bid events sent from the backend match this shape:

```json
{
  "type": "bid_placed",
  "auction_id": 123,
  "data": {
    "bid": { "id": 1, "auctionId": 123, "bidder": { "id": 5, "username": "alice", "avatar": "" }, "amount": "50000.00", "isWinning": true, "createdAt": "..." },
    "current_bid": "50000.00",
    "bid_count": 15
  },
  "timestamp": "2024-01-15T12:00:00Z"
}
```

### Notes

- Responses use camelCase field names where your frontend types expect them (`createdAt`, `currentBid`, etc.).
- Google OAuth endpoint is stubbed; you can later integrate `django-allauth` or `social-auth-app-django`.
- Ensure Redis is running for Channels (`redis-server`) in development.

### B. Windows Setup (FULL GUIDE)

###Step 1: Create Virtual Environment

```bash
cd backend
py -3 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

###Step 2: Install PostgreSQL on Windows

###Download PostgreSQL for Windows

###Use pgAdmin to create DB:
```bash
CREATE DATABASE car_auction_db;
CREATE USER auction_user WITH PASSWORD 'bazenga123';
GRANT ALL PRIVILEGES ON DATABASE car_auction_db TO auction_user;

```

##Step 3: Install Redis on Windows

##Use Memurai (Redis-compatible Windows version):

##Download Memurai (free version)

##Start service:
```bash
memurai.exe

```

###Step 4: Run Backend
```bash
python manage.py makemigrations
python manage.py migrate
python manage.py runserver

```

