from fastapi import FastAPI
import redis
import os
import json

from sqlalchemy import create_engine,Column,Integer,String
from sqlalchemy.orm import sessionmaker,declarative_base


app = FastAPI()
#Connect to redis using service name
redis_host = os.getenv("REDIS_HOST","redis")

r = redis.Redis(
                host=redis_host,
                port=6379,
                decode_responses=True)
#---------------------------------
#PostgreSQL Configuration
#---------------------------------

#Get Credentials from environment variables (injected by K8s Secrets)

db_user = os.getenv("DB_USER","postgres")
db_pass = os.getenv("DB_PASS","password")
db_name = os.getenv("DB_NAME","postgres")

#Constructs the URL dynamically

DATABASE_URL = f"postgresql://{db_user}:{db_pass}@postgres:5432/{db_name}"

engine = create_engine(DATABASE_URL,pool_pre_ping=True) #This checks if the connection is alive before using  it
print("Added pool_pre_ping=True in engine")

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()

#--------------------------
# User Table Model
#--------------------------

class User(Base):
   __tablename__ = "users"

   id = Column(Integer,primary_key=True,index=True)
   name = Column(String,index=True)

#create tables in database
Base.metadata.create_all(bind=engine)
#---------------------------
#Routes
#---------------------------

@app.get("/")
def read_root():
    try:
        visits = r.incr("counter")
        pod_name = os.getenv("HOSTNAME")
        return {"message":"Hello From FastAPI with Redis ","Visits":visits,"pod":pod_name}
    except Excption as e:
        return {"error":str(e)}

@app.post("/users/{name}")
def create_user(name: str):

    db =  SessionLocal()
    try:
        new_user = User(name=name)
        db.add(new_user)
        db.commit()

        # INVALIDATE CACHE: Delete the "users_list" key so the next GET fetches fresh data
        r.delete("users_list")

        return {"message": f"User {name} created"}
    finally:
        db.close() #Always close the Session to pevent  connection leaks

@app.get("/users")
def get_users():
    # 1. Try to get data from Redis
    cached_users = r.get("users_list")

    if cached_users:
        print("returning data from Redis cache")
        return json.loads(cached_users)
    # 2. If not in cache , query Postgres
    print("Cache miss: Querying Postgres")

    db = SessionLocal()

    try:
        users = db.query(User).all()
        user_list = [{"id":u.id,"name":u.name} for u in users]

        #DEBUG : Add this print to see if we reach this point
        print(f"Attempting to cache {len(user_list)} users in Redis...")

        # 3. Store in Redis for 60 seconds
        r.setex("users_list",60,json.dumps(user_list))

        return user_list
    except exception as e:
        print(f"DATABASE OR REDIS ERROR: {E}")
        return []

    finally:
        db.close()

@app.get("/health")
def health():
    return {"status":"healthy"}
