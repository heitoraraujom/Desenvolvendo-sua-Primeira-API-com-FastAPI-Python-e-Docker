from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.security import OAuth2PasswordBearer
from fastapi_pagination import Page, add_pagination, paginate, Params
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timedelta
from jose import JWTError, jwt
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, String, Float, ForeignKey, DateTime, select
from databases import Database
from sqlalchemy.exc import IntegrityError

# -----------------------------
# Configuração do banco
# -----------------------------
DATABASE_URL = "sqlite:///./bank.db"
database = Database(DATABASE_URL)
metadata = MetaData()
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

accounts = Table(
    "accounts",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("owner", String, nullable=False),
    Column("balance", Float, default=0),
)

transactions = Table(
    "transactions",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("account_id", Integer, ForeignKey("accounts.id")),
    Column("type", String, nullable=False),
    Column("amount", Float, nullable=False),
    Column("timestamp", DateTime(timezone=True), default=datetime.utcnow)
)

athletes = Table(
    "athletes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String, nullable=False),
    Column("cpf", String, unique=True, nullable=False),
    Column("centro_treinamento", String),
    Column("categoria", String)
)

metadata.create_all(engine)

# -----------------------------
# Schemas Pydantic
# -----------------------------
class AthleteBase(BaseModel):
    nome: str
    cpf: str
    centro_treinamento: Optional[str] = None
    categoria: Optional[str] = None

class AthleteCreate(AthleteBase):
    pass

class AthleteResponse(BaseModel):
    nome: str
    centro_treinamento: Optional[str]
    categoria: Optional[str]

    class Config:
        orm_mode = True

# -----------------------------
# Configuração JWT
# -----------------------------
SECRET_KEY = "SUA_CHAVE_SECRETA_AQUI"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

async def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Token inválido")
        return username
    except JWTError:
        raise HTTPException(status_code=401, detail="Token inválido")

# -----------------------------
# FastAPI
# -----------------------------
app = FastAPI(title="API Bancária e Atletas")
add_pagination(app)

@app.on_event("startup")
async def startup():
    await database.connect()

@app.on_event("shutdown")
async def shutdown():
    await database.disconnect()

# -----------------------------
# Endpoint JWT
# -----------------------------
@app.post("/token")
async def login(username: str):
    access_token = create_access_token({"sub": username})
    return {"access_token": access_token, "token_type": "bearer"}

# -----------------------------
# Endpoints Atletas
# -----------------------------
@app.post("/athletes/", response_model=AthleteResponse)
async def create_athlete(athlete: AthleteCreate, current_user: str = Depends(get_current_user)):
    query = athletes.insert().values(
        nome=athlete.nome,
        cpf=athlete.cpf,
        centro_treinamento=athlete.centro_treinamento,
        categoria=athlete.categoria
    )
    try:
        athlete_id = await database.execute(query)
        ath = await database.fetch_one(select(athletes).where(athletes.c.id == athlete_id))
        return ath
    except IntegrityError:
        raise HTTPException(status_code=303, detail=f"Já existe um atleta cadastrado com o cpf: {athlete.cpf}")

@app.get("/athletes/", response_model=Page[AthleteResponse])
async def list_athletes(
    nome: Optional[str] = Query(None),
    cpf: Optional[str] = Query(None),
    params: Params = Depends(),
    current_user: str = Depends(get_current_user)
):
    query = select(athletes)
    if nome:
        query = query.where(athletes.c.nome == nome)
    if cpf:
        query = query.where(athletes.c.cpf == cpf)
    result = await database.fetch_all(query)
    return paginate(result, params)
