# Auth Testing Playbook (Bidding Platform V3)

## Endpoints
- POST /api/auth/register
- POST /api/auth/login
- POST /api/auth/logout
- GET  /api/auth/me

## Seeded Admin
- email: admin@biddingplatform.com
- password: Admin@123
- role: platform_admin

## Curl Test
```
API_URL=$(grep REACT_APP_BACKEND_URL /app/frontend/.env | cut -d '=' -f2)
curl -c /tmp/cookies.txt -X POST "$API_URL/api/auth/login" -H "Content-Type: application/json" -d '{"email":"admin@biddingplatform.com","password":"Admin@123"}'
curl -b /tmp/cookies.txt "$API_URL/api/auth/me"
```

## Mongo Verification
```
mongosh
use bidding_platform
db.users.findOne({email:"admin@biddingplatform.com"})
db.users.getIndexes()
```
Verify bcrypt hash begins with `$2b$` and unique index on email.
