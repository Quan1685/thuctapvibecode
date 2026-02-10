from fastapi import FastAPI, Depends, HTTPException, Request, Response, WebSocket, WebSocketDisconnect, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from pydantic import BaseModel
import jwt
import redis.asyncio as redis
import json
import asyncio
import database, auth
from database import User, Booking, get_db

app = FastAPI(title="Booking")

# Create database tables
database.Base.metadata.create_all(bind=database.engine)


# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For development; restrict this in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

import os



redis_host = os.getenv("REDIS_HOST", "localhost")
redis_port = int(os.getenv("REDIS_PORT", 6379))

redis_client = redis.Redis(
    host=redis_host,
    port=redis_port,
    db=0,
    decode_responses=True
)
class UserCreate(BaseModel):
    username: str
    password: str


class BookingCreate(BaseModel):
    room_number: str
    customer_name: str



async def get_current_user(request: Request, token: str = Depends(auth.oauth2_scheme), db: Session = Depends(get_db)):
    if not token:
        token = request.cookies.get("access_token")

    if not token:
        raise HTTPException(status_code=401, detail="Chưa xác thực")

    try:
        payload = jwt.decode(token, auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Token invalid")
    except:
        raise HTTPException(status_code=401, detail="Token invalid or expired")

    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def get_smallest_available_id(db: Session, x):
    ids = [r[0] for r in db.query(x.id).all()]
    ids.sort()
    
    smallest_id = 1
    for i in ids:
        if i == smallest_id:
            smallest_id += 1
        elif i > smallest_id:
            break
            
    return smallest_id

@app.post("/register")
def register(user_data: UserCreate, db: Session = Depends(get_db)):

    existing_user = db.query(User).filter(User.username == user_data.username).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Username đã tồn tại")

    # Tạo mới
    new_id = get_smallest_available_id(db, User)
    new_user = User(
        id=new_id,
        username=user_data.username,
        hashed_password=auth.get_password_hash(user_data.password)
    )
    db.add(new_user)
    db.commit()
    return {"msg": "Đăng ký thành công"}


@app.post("/login")
async def login(response: Response, form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Sai tài khoản hoặc mật khẩu")

    # Check active session lock
    lock_exists = await redis_client.exists(f"active_user:{user.username}")
    if lock_exists:
        raise HTTPException(status_code=400, detail="Tài khoản đang được đăng nhập ở nơi khác")

    token = auth.create_access_token(data={"sub": user.username})

    # Initialize counter and set lock
    await redis_client.setex(f"active_user:{user.username}", auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60, "1")


    response.set_cookie(key="access_token", value=token, httponly=True)
    return {"access_token": token, "token_type": "bearer"}


@app.post("/book-room")
def book_room(
        booking_data: BookingCreate,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user)
):
    # Check if room is already booked
    existing_booking = db.query(Booking).filter(Booking.room_number == booking_data.room_number).first()
    if existing_booking:
        raise HTTPException(status_code=400, detail="Phòng đã được đặt trước đó")

    new_id = get_smallest_available_id(db, Booking)
    new_booking = Booking(
        id=new_id,
        room_number=booking_data.room_number,
        customer_name=booking_data.customer_name,
        user_id=current_user.id
    )
    db.add(new_booking)
    db.commit()
    db.refresh(new_booking)
    return {"msg": "Đặt phòng thành công", "booking_id": new_booking.id}
@app.post("/logout")
async def logout(response: Response, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    response.delete_cookie("access_token")

    await redis_client.delete(f"active_user:{current_user.username}")

    db.query(Booking).filter(Booking.user_id == current_user.id).delete()
    db.commit()

    return {"msg": "Đăng xuất thành công"}

@app.get("/check-room/{room_number}")
def check_room(room_number: str, db: Session = Depends(get_db)):
    booking = db.query(Booking).filter(Booking.room_number == room_number).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Phòng chưa được đặt")
    return {"msg": "Phòng hợp lệ"}


@app.websocket("/ws/session")
async def session_endpoint(websocket: WebSocket, token: str = Query(...)):
    await websocket.accept()
    
    try:
        payload = jwt.decode(token, auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
    except Exception as e:
        print(f"Session WS Auth Error: {e}")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    print(f"Session started for user: {username}")
    
    # Increment session counter if it's not the first connection
    # (The first one was set in /login, but here we can just use incr)
    # If the key doesn't exist (e.g. expired but WS reconnecting), this resets it.
    await redis_client.incr(f"active_user:{username}")
    await redis_client.expire(f"active_user:{username}", auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    
    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        print(f"Session disconnected for user: {username}. Decrementing counter.")
        count = await redis_client.decr(f"active_user:{username}")
        if count <= 1: # We started at "1" in login + "1" in WS connect = 2. 
                      # Wait, let's simplify logic.
            # If login sets to 1, and WS connect increments to 2.
            # If WS disconnects, count becomes 1.
            # But we want the lock to be cleared when the tab is gone.
            # Let's adjust /login to just check existence, and WS to handle the count.
            pass
        
        # Robust logic: if count reaches zero or less, delete the key.
        # But wait, we want to allow only ONE tab effectively if we want strict single session.
        # If user opens multiple tabs of the SAME session storage (not possible with sessionStorage), it's fine.
        # The user's request is "1 account many tabs" error.
        # This usually means if the user LOGS IN again in another browser/incognito, it should fail.
        
        if count <= 1: # 1 because of the initial set in login. 
            # Actually, to be safe, if it's <= 1, it means no more active WebSockets.
            await redis_client.delete(f"active_user:{username}")


@app.websocket("/ws/{room_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str, token: str = Query(...)):
    await websocket.accept()
    

    try:
        payload = jwt.decode(token, auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
    except Exception as e:
        print(f"WS Auth Error: {e}")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    pubsub = redis_client.pubsub()
    await pubsub.subscribe(f"room:{room_id}")


    async def redis_reader():
        try:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    try:
                        await websocket.send_text(message["data"])
                    except Exception as e:

                        print(f"WS Send Error: {e}")
                        break
        except Exception as e:
            print(f"Redis Reader Error: {e}")

    reader_task = asyncio.create_task(redis_reader())


    await redis_client.sadd(f"room:{room_id}:members", username)
    
    # Notify others that user joined
    await redis_client.publish(
        f"room:{room_id}",
        f"{username} đã tham gia phòng"
    )

    try:
        while True:
            data = await websocket.receive_text()

            try:
                message_data = json.loads(data)
                action = message_data.get("action")

                if action == "select_song":
                    song_name = message_data.get("song_name")

                    await redis_client.publish(
                        f"room:{room_id}",
                        f"{username} đã chọn bài {song_name}"
                    )



            except json.JSONDecodeError:
                pass

    except WebSocketDisconnect:

        reader_task.cancel()
        await redis_client.srem(f"room:{room_id}:members", username)
        
        # Room disconnection shouldn't necessarily delete the global session lock 
        # if the session WS is still active. 
        # Removing this line to prevent premature session termination.
        # await redis_client.delete(f"active_user:{username}")

        member_count = await redis_client.scard(f"room:{room_id}:members")
        if member_count == 0:
            print(f"Room {room_id} is empty. Deleting booking.")

            db_clean = database.SessionLocal()
            try:
                db_clean.query(Booking).filter(Booking.room_number == room_id).delete()
                db_clean.commit()
            except Exception as e:
                print(f"Error deleting room {room_id}: {e}")
                db_clean.rollback()
            finally:
                db_clean.close()
                

        await redis_client.publish(f"room:{room_id}", f"{username} đã rời phòng.")