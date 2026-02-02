
from fastapi import FastAPI, HTTPException, Depends, WebSocket, WebSocketDisconnect, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List, Dict, Optional
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship, Session
from datetime import datetime
import hashlib
import json
import os
import uuid
import asyncio
from pathlib import Path
from dotenv import load_dotenv
import openai

# Configuration de la base de données
SQLALCHEMY_DATABASE_URL = "postgresql://chatapp_user:Cheick2002@localhost:5432/chatapp_db"

# Charger les variables d'environnement
load_dotenv()

# Configuration OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-3.5-turbo")

# Initialiser OpenAI client
if OPENAI_API_KEY:
    openai.api_key = OPENAI_API_KEY
else:
    print("⚠️  OpenAI API key not found. AI features will be disabled.")

# Création de la base de données
engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# Définition des modèles de données
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    email = Column(String(120), unique=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

class Conversation(Base):
    __tablename__ = "conversations"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    is_group = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    sender_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    content = Column(String(255), nullable=False)
    sent_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class ConversationParticipant(Base):
    __tablename__ = "conversation_participants"
    conversation_id = Column(Integer, ForeignKey("conversations.id"), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    joined_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class MediaMessage(Base):
    __tablename__ = "media_messages"
    id = Column(Integer, primary_key=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    sender_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_type = Column(String(50), nullable=False)  # audio, video, image, document
    file_name = Column(String(255), nullable=False)
    file_size = Column(Integer, nullable=False)
    sent_at = Column(DateTime, default=datetime.utcnow, nullable=False)

# Création des tables dans la base de données
Base.metadata.create_all(bind=engine)

# Création du répertoire pour les fichiers médias
MEDIA_DIR = Path("media_files")
MEDIA_DIR.mkdir(exist_ok=True)

# Définition des schémas pour les API
class UserSchema(BaseModel):
    id: int
    username: str
    email: str
    hashed_password: str
    created_at: datetime
    is_active: bool

class UserCreateSchema(BaseModel):
    username: str
    email: str
    password: str

class UserLoginSchema(BaseModel):
    username: str
    password: str

class LoginResponseSchema(BaseModel):
    message: str
    user_id: int
    username: str

class ConversationSchema(BaseModel):
    id: int
    name: str
    is_group: bool
    created_at: datetime

class MessageSchema(BaseModel):
    id: int
    conversation_id: int
    sender_id: int
    content: str
    sent_at: datetime

class ConversationParticipantSchema(BaseModel):
    conversation_id: int
    user_id: int
    joined_at: datetime

# Fonction pour obtenir une session de base de données
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Création de l'application FastAPI
app = FastAPI()

# Configuration CORS pour autoriser les connexions WebSocket
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # À adapter en production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Gestionnaire de connexions WebSocket
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[int, WebSocket] = {}
        self.conversation_connections: Dict[int, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, user_id: int):
        await websocket.accept()
        self.active_connections[user_id] = websocket
        
    def disconnect(self, user_id: int):
        if user_id in self.active_connections:
            del self.active_connections[user_id]
        
        # Nettoyer les connexions de conversation
        for conversation_id, connections in self.conversation_connections.items():
            if websocket in connections:
                connections.remove(websocket)

    async def connect_to_conversation(self, websocket: WebSocket, conversation_id: int):
        if conversation_id not in self.conversation_connections:
            self.conversation_connections[conversation_id] = []
        self.conversation_connections[conversation_id].append(websocket)

    async def send_personal_message(self, message: str, websocket: WebSocket):
        await websocket.send_text(message)

    async def broadcast_to_conversation(self, message: str, conversation_id: int):
        if conversation_id in self.conversation_connections:
            for connection in self.conversation_connections[conversation_id]:
                await connection.send_text(message)

manager = ConnectionManager()

# WebSocket endpoint pour le chat en temps réel
@app.websocket("/ws/{conversation_id}/{user_id}")
async def websocket_endpoint(websocket: WebSocket, conversation_id: int, user_id: int):
    # Vérifier que l'utilisateur participe à la conversation
    db = SessionLocal()
    participant = db.query(ConversationParticipant).filter(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id
    ).first()
    db.close()
    
    if not participant:
        await websocket.close(code=1008, reason="User is not a participant of this conversation")
        return
    
    await manager.connect(websocket, user_id)
    await manager.connect_to_conversation(websocket, conversation_id)
    
    try:
        while True:
            data = await websocket.receive_text()
            # Parser le message JSON
            try:
                message_data = json.loads(data)
                content = message_data.get("content", "")
                
                if content:
                    # Enregistrer le message dans la base de données
                    db = SessionLocal()
                    new_message = Message(
                        conversation_id=conversation_id,
                        sender_id=user_id,
                        content=content
                    )
                    db.add(new_message)
                    db.commit()
                    db.refresh(new_message)
                    
                    # Obtenir les informations de l'expéditeur
                    sender = db.query(User).filter(User.id == user_id).first()
                    db.close()
                    
                    # Créer le message à diffuser
                    message_to_send = {
                        "id": new_message.id,
                        "conversation_id": conversation_id,
                        "sender_id": user_id,
                        "sender_username": sender.username if sender else "Unknown",
                        "content": content,
                        "sent_at": new_message.sent_at.isoformat()
                    }
                    
                    # Diffuser à tous les participants de la conversation
                    await manager.broadcast_to_conversation(json.dumps(message_to_send), conversation_id)
                    
            except json.JSONDecodeError:
                await manager.send_personal_message("Invalid JSON format", websocket)
                
    except WebSocketDisconnect:
        manager.disconnect(user_id)
        await manager.broadcast_to_conversation(f"User {user_id} left the conversation", conversation_id)

# API pour gérer les utilisateurs
@app.post("/users/")
def create_user(user: UserSchema):
    db = next(get_db())
    new_user = User(username=user.username, email=user.email, hashed_password=user.hashed_password)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.get("/users/")
def read_users():
    db = next(get_db())
    users = db.query(User).all()
    return users

@app.get("/users/{user_id}")
def read_user(user_id: int):
    db = next(get_db())
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@app.put("/users/{user_id}")
def update_user(user_id: int, user: UserSchema):
    db = next(get_db())
    existing_user = db.query(User).filter(User.id == user_id).first()
    if existing_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    existing_user.username = user.username
    existing_user.email = user.email
    existing_user.hashed_password = user.hashed_password
    db.commit()
    db.refresh(existing_user)
    return existing_user

@app.delete("/users/{user_id}")
def delete_user(user_id: int):
    db = next(get_db())
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    db.delete(user)
    db.commit()
    return {"message": "User deleted"}

# API pour gérer les conversations
@app.post("/conversations/")
def create_conversation(conversation: ConversationSchema):
    db = next(get_db())
    new_conversation = Conversation(name=conversation.name, is_group=conversation.is_group)
    db.add(new_conversation)
    db.commit()
    db.refresh(new_conversation)
    return new_conversation

@app.get("/conversations/")
def read_conversations():
    db = next(get_db())
    conversations = db.query(Conversation).all()
    return conversations

@app.get("/conversations/{conversation_id}")
def read_conversation(conversation_id: int):
    db = next(get_db())
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation

@app.put("/conversations/{conversation_id}")
def update_conversation(conversation_id: int, conversation: ConversationSchema):
    db = next(get_db())
    existing_conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if existing_conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    existing_conversation.name = conversation.name
    existing_conversation.is_group = conversation.is_group
    db.commit()
    db.refresh(existing_conversation)
    return existing_conversation

@app.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int):
    db = next(get_db())
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.delete(conversation)
    db.commit()
    return {"message": "Conversation deleted"}

# API pour gérer les messages
@app.post("/messages/")
def create_message(message: MessageSchema):
    db = next(get_db())
    new_message = Message(conversation_id=message.conversation_id, sender_id=message.sender_id, content=message.content)
    db.add(new_message)
    db.commit()
    db.refresh(new_message)
    return new_message

@app.get("/messages/")
def read_messages():
    db = next(get_db())
    messages = db.query(Message).all()
    return messages

@app.get("/messages/{message_id}")
def read_message(message_id: int):
    db = next(get_db())
    message = db.query(Message).filter(Message.id == message_id).first()
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    return message

@app.put("/messages/{message_id}")
def update_message(message_id: int, message: MessageSchema):
    db = next(get_db())
    existing_message = db.query(Message).filter(Message.id == message_id).first()
    if existing_message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    existing_message.conversation_id = message.conversation_id
    existing_message.sender_id = message.sender_id
    existing_message.content = message.content
    db.commit()
    db.refresh(existing_message)
    return existing_message

@app.delete("/messages/{message_id}")
def delete_message(message_id: int):
    db = next(get_db())
    message = db.query(Message).filter(Message.id == message_id).first()
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    db.delete(message)
    db.commit()
    return {"message": "Message deleted"}

# API pour gérer les participants à une conversation
@app.post("/conversations/{conversation_id}/participants/")
def add_participant(conversation_id: int, user_id: int):
    db = next(get_db())
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    new_participant = ConversationParticipant(conversation_id=conversation_id, user_id=user_id)
    db.add(new_participant)
    db.commit()
    db.refresh(new_participant)
    return new_participant

@app.get("/conversations/{conversation_id}/participants/")
def read_participants(conversation_id: int):
    db = next(get_db())
    participants = db.query(ConversationParticipant).filter(ConversationParticipant.conversation_id == conversation_id).all()
    return participants

@app.delete("/conversations/{conversation_id}/participants/{user_id}")
def remove_participant(conversation_id: int, user_id: int):
    db = next(get_db())
    participant = db.query(ConversationParticipant).filter(ConversationParticipant.conversation_id == conversation_id, ConversationParticipant.user_id == user_id).first()
    if participant is None:
        raise HTTPException(status_code=404, detail="Participant not found")
    db.delete(participant)
    db.commit()
    return {"message": "Participant removed"}

# API pour l'inscription d'un nouvel utilisateur
@app.post("/register/", response_model=LoginResponseSchema)
def register_user(user: UserCreateSchema):
    db = next(get_db())
    
    # Vérifier si l'utilisateur existe déjà
    existing_user = db.query(User).filter(User.username == user.username).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Username already registered")
    
    # Vérifier si l'email est déjà utilisé
    existing_email = db.query(User).filter(User.email == user.email).first()
    if existing_email:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Hacher le mot de passe
    hashed_password = hashlib.sha256(user.password.encode()).hexdigest()
    
    # Créer le nouvel utilisateur
    new_user = User(
        username=user.username,
        email=user.email,
        hashed_password=hashed_password
    )
    
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return {
        "message": "User registered successfully",
        "user_id": new_user.id,
        "username": new_user.username
    }

# API pour la connexion d'un utilisateur
@app.post("/login/", response_model=LoginResponseSchema)
def login_user(user: UserLoginSchema):
    db = next(get_db())
    
    # Hacher le mot de passe fourni
    hashed_password = hashlib.sha256(user.password.encode()).hexdigest()
    
    # Rechercher l'utilisateur
    db_user = db.query(User).filter(User.username == user.username).first()
    
    if not db_user:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    
    if not db_user.is_active:
        raise HTTPException(status_code=401, detail="Account is deactivated")
    
    if db_user.hashed_password != hashed_password:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    
    return {
        "message": "Login successful",
        "user_id": db_user.id,
        "username": db_user.username
    }

# API pour rechercher des utilisateurs par nom d'utilisateur
@app.get("/users/search/", response_model=List[UserSchema])
def search_users(username: str, db: Session = Depends(get_db)):
    """Rechercher des utilisateurs par nom d'utilisateur (partiel)"""
    users = db.query(User).filter(
        User.username.ilike(f"%{username}%"),
        User.is_active == True
    ).all()
    return users

# API pour obtenir la liste de tous les utilisateurs actifs
@app.get("/users/active/", response_model=List[UserSchema])
def get_active_users(db: Session = Depends(get_db)):
    """Obtenir la liste de tous les utilisateurs actifs"""
    users = db.query(User).filter(User.is_active == True).all()
    return users

# API pour créer une conversation privée entre deux utilisateurs
class PrivateConversationRequest(BaseModel):
    user1_id: int
    user2_id: int

@app.post("/conversations/private/")
def create_private_conversation(request: PrivateConversationRequest, db: Session = Depends(get_db)):
    """Créer une conversation privée entre deux utilisateurs"""
    user1_id = request.user1_id
    user2_id = request.user2_id
    
    # Vérifier que les utilisateurs existent et sont actifs
    user1 = db.query(User).filter(User.id == user1_id, User.is_active == True).first()
    user2 = db.query(User).filter(User.id == user2_id, User.is_active == True).first()
    
    if not user1 or not user2:
        raise HTTPException(status_code=404, detail="One or both users not found or inactive")
    
    if user1_id == user2_id:
        raise HTTPException(status_code=400, detail="Cannot create private conversation with yourself")
    
    # Créer la conversation
    conversation_name = f"Private chat between {user1.username} and {user2.username}"
    new_conversation = Conversation(name=conversation_name, is_group=False)
    db.add(new_conversation)
    db.commit()
    db.refresh(new_conversation)
    
    # Ajouter les participants
    participant1 = ConversationParticipant(conversation_id=new_conversation.id, user_id=user1_id)
    participant2 = ConversationParticipant(conversation_id=new_conversation.id, user_id=user2_id)
    
    db.add(participant1)
    db.add(participant2)
    db.commit()
    
    return {
        "message": "Private conversation created successfully",
        "conversation_id": new_conversation.id,
        "conversation_name": new_conversation.name,
        "participants": [user1.username, user2.username]
    }

# API pour obtenir les conversations d'un utilisateur
@app.get("/users/{user_id}/conversations/")
def get_user_conversations(user_id: int, db: Session = Depends(get_db)):
    """Obtenir toutes les conversations auxquelles participe un utilisateur"""
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found or inactive")
    
    conversations = db.query(Conversation).join(ConversationParticipant).filter(
        ConversationParticipant.user_id == user_id
    ).all()
    
    return conversations

# API pour obtenir les participants d'une conversation
@app.get("/conversations/{conversation_id}/participants/details/")
def get_conversation_participants_details(conversation_id: int, db: Session = Depends(get_db)):
    """Obtenir les détails des participants d'une conversation"""
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    participants = db.query(User).join(ConversationParticipant).filter(
        ConversationParticipant.conversation_id == conversation_id
    ).all()
    
    return participants

# API pour envoyer un message dans une conversation
@app.post("/conversations/{conversation_id}/messages/")
def send_message(conversation_id: int, user_id: int, content: str, db: Session = Depends(get_db)):
    """Envoyer un message dans une conversation"""
    # Vérifier que l'utilisateur participe à la conversation
    participant = db.query(ConversationParticipant).filter(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id
    ).first()
    
    if not participant:
        raise HTTPException(status_code=403, detail="User is not a participant of this conversation")
    
    # Créer le message
    new_message = Message(
        conversation_id=conversation_id,
        sender_id=user_id,
        content=content
    )
    
    db.add(new_message)
    db.commit()
    db.refresh(new_message)
    
    return {
        "message": "Message sent successfully",
        "message_id": new_message.id,
        "conversation_id": conversation_id,
        "sender_id": user_id,
        "content": content,
        "sent_at": new_message.sent_at
    }

# API pour obtenir les messages d'une conversation
@app.get("/conversations/{conversation_id}/messages/")
def get_conversation_messages(conversation_id: int, db: Session = Depends(get_db)):
    """Obtenir tous les messages d'une conversation"""
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    messages = db.query(Message).filter(Message.conversation_id == conversation_id).order_by(Message.sent_at).all()
    
    # Ajouter les informations de l'expéditeur
    result = []
    for message in messages:
        sender = db.query(User).filter(User.id == message.sender_id).first()
        result.append({
            "id": message.id,
            "conversation_id": message.conversation_id,
            "sender_id": message.sender_id,
            "sender_username": sender.username if sender else "Unknown",
            "content": message.content,
            "sent_at": message.sent_at
        })
    
    return result

# ========================================
# FONCTIONNALITÉS DE COMMUNICATION AVANCÉES
# ========================================

# 1. CONVERSATIONS DE GROUPE
@app.post("/conversations/group/")
def create_group_conversation(name: str = Form(...), creator_id: int = Form(...), user_ids: List[int] = Form(...), db: Session = Depends(get_db)):
    """Créer une conversation de groupe avec plusieurs utilisateurs"""
    # Vérifier que le créateur existe
    creator = db.query(User).filter(User.id == creator_id, User.is_active == True).first()
    if not creator:
        raise HTTPException(status_code=404, detail="Creator not found or inactive")
    
    # Vérifier que tous les utilisateurs existent et sont actifs
    users = db.query(User).filter(User.id.in_(user_ids), User.is_active == True).all()
    if len(users) != len(user_ids):
        raise HTTPException(status_code=404, detail="One or more users not found or inactive")
    
    # Créer la conversation de groupe
    new_conversation = Conversation(name=name, is_group=True)
    db.add(new_conversation)
    db.commit()
    db.refresh(new_conversation)
    
    # Ajouter tous les participants (créateur + utilisateurs)
    all_participants = [creator_id] + user_ids
    for user_id in all_participants:
        participant = ConversationParticipant(conversation_id=new_conversation.id, user_id=user_id)
        db.add(participant)
    
    db.commit()
    
    return {
        "message": "Group conversation created successfully",
        "conversation_id": new_conversation.id,
        "conversation_name": new_conversation.name,
        "participants_count": len(all_participants)
    }

@app.put("/conversations/{conversation_id}/participants/add/")
async def add_user_to_group(conversation_id: int, user_id: int, db: Session = Depends(get_db)):
    """Ajouter un utilisateur à une conversation de groupe"""
    # Vérifier que la conversation existe et est un groupe
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.is_group == True).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="Group conversation not found")
    
    # Vérifier que l'utilisateur existe et est actif
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found or inactive")
    
    # Vérifier que l'utilisateur n'est pas déjà participant
    existing_participant = db.query(ConversationParticipant).filter(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id
    ).first()
    
    if existing_participant:
        raise HTTPException(status_code=400, detail="User is already a participant")
    
    # Ajouter l'utilisateur à la conversation
    new_participant = ConversationParticipant(conversation_id=conversation_id, user_id=user_id)
    db.add(new_participant)
    db.commit()
    
    # Diffuser un message aux participants
    await manager.broadcast_to_conversation(
        json.dumps({
            "type": "user_joined",
            "conversation_id": conversation_id,
            "user_id": user_id,
            "username": user.username,
            "message": f"{user.username} has joined the group"
        }), 
        conversation_id
    )
    
    return {
        "message": f"User {user.username} added to group successfully",
        "conversation_id": conversation_id
    }

# 2. MESSAGES VOCAUX
@app.post("/conversations/{conversation_id}/voice-messages/")
async def send_voice_message(
    conversation_id: int, 
    user_id: int, 
    voice_file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """Envoyer un message vocal dans une conversation"""
    # Vérifier que l'utilisateur participe à la conversation
    participant = db.query(ConversationParticipant).filter(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id
    ).first()
    
    if not participant:
        raise HTTPException(status_code=403, detail="User is not a participant of this conversation")
    
    # Générer un nom de fichier unique
    file_extension = voice_file.filename.split('.')[-1] if '.' in voice_file.filename else 'webm'
    unique_filename = f"voice_{conversation_id}_{user_id}_{uuid.uuid4().hex}.{file_extension}"
    file_path = MEDIA_DIR / unique_filename
    
    # Enregistrer le fichier
    with open(file_path, "wb") as buffer:
        content = await voice_file.read()
        buffer.write(content)
    
    # Enregistrer dans la base de données
    media_message = MediaMessage(
        conversation_id=conversation_id,
        sender_id=user_id,
        file_path=str(file_path),
        file_type="audio",
        file_name=voice_file.filename,
        file_size=len(content)
    )
    
    db.add(media_message)
    db.commit()
    db.refresh(media_message)
    
    # Obtenir les informations de l'expéditeur
    sender = db.query(User).filter(User.id == user_id).first()
    
    # Créer le message à diffuser
    message_to_send = {
        "id": media_message.id,
        "conversation_id": conversation_id,
        "sender_id": user_id,
        "sender_username": sender.username if sender else "Unknown",
        "type": "voice_message",
        "file_path": f"/media/{unique_filename}",
        "file_name": voice_file.filename,
        "file_size": len(content),
        "sent_at": media_message.sent_at.isoformat()
    }
    
    # Diffuser à tous les participants
    await manager.broadcast_to_conversation(json.dumps(message_to_send), conversation_id)
    
    return {
        "message": "Voice message sent successfully",
        "media_id": media_message.id,
        "file_path": f"/media/{unique_filename}",
        "file_size": len(content)
    }

# 3. PARTAGE DE FICHIERS
@app.post("/conversations/{conversation_id}/files/")
async def share_file(
    conversation_id: int,
    user_id: int,
    file: UploadFile = File(...),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Partager un fichier dans une conversation"""
    # Vérifier que l'utilisateur participe à la conversation
    participant = db.query(ConversationParticipant).filter(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id
    ).first()
    
    if not participant:
        raise HTTPException(status_code=403, detail="User is not a participant of this conversation")
    
    # Déterminer le type de fichier
    file_extension = file.filename.split('.')[-1].lower() if '.' in file.filename else ''
    if file.content_type and file.content_type.startswith('image/'):
        file_type = "image"
    elif file.content_type and file.content_type.startswith('video/'):
        file_type = "video"
    elif file.content_type and file.content_type.startswith('audio/'):
        file_type = "audio"
    elif file_extension in ['pdf', 'doc', 'docx', 'txt', 'xlsx']:
        file_type = "document"
    else:
        file_type = "file"
    
    # Générer un nom de fichier unique
    unique_filename = f"{file_type}_{conversation_id}_{user_id}_{uuid.uuid4().hex}_{file.filename}"
    file_path = MEDIA_DIR / unique_filename
    
    # Enregistrer le fichier
    with open(file_path, "wb") as buffer:
        content = await file.read()
        buffer.write(content)
    
    # Enregistrer dans la base de données
    media_message = MediaMessage(
        conversation_id=conversation_id,
        sender_id=user_id,
        file_path=str(file_path),
        file_type=file_type,
        file_name=file.filename,
        file_size=len(content)
    )
    
    db.add(media_message)
    db.commit()
    db.refresh(media_message)
    
    # Obtenir les informations de l'expéditeur
    sender = db.query(User).filter(User.id == user_id).first()
    
    # Créer le message à diffuser
    message_to_send = {
        "id": media_message.id,
        "conversation_id": conversation_id,
        "sender_id": user_id,
        "sender_username": sender.username if sender else "Unknown",
        "type": "file_share",
        "file_type": file_type,
        "file_path": f"/media/{unique_filename}",
        "file_name": file.filename,
        "file_size": len(content),
        "description": description,
        "sent_at": media_message.sent_at.isoformat()
    }
    
    # Diffuser à tous les participants
    await manager.broadcast_to_conversation(json.dumps(message_to_send), conversation_id)
    
    return {
        "message": "File shared successfully",
        "media_id": media_message.id,
        "file_type": file_type,
        "file_path": f"/media/{unique_filename}",
        "file_size": len(content)
    }

# 4. APPELS VIDÉO/AUDIO
@app.post("/conversations/{conversation_id}/calls/start/")
async def start_call(conversation_id: int, user_id: int = Form(...), call_type: str = Form(...), db: Session = Depends(get_db)):
    """Démarrer un appel vidéo ou audio"""
    # Vérifier que l'utilisateur participe à la conversation
    participant = db.query(ConversationParticipant).filter(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id
    ).first()
    
    if not participant:
        raise HTTPException(status_code=403, detail="User is not a participant of this conversation")
    
    if call_type not in ["audio", "video"]:
        raise HTTPException(status_code=400, detail="Call type must be 'audio' or 'video'")
    
    # Générer un ID d'appel unique
    call_id = f"call_{conversation_id}_{uuid.uuid4().hex}"
    
    # Créer le message d'appel
    call_message = {
        "type": "call_started",
        "call_id": call_id,
        "conversation_id": conversation_id,
        "initiator_id": user_id,
        "call_type": call_type,
        "timestamp": datetime.utcnow().isoformat()
    }
    
    # Diffuser à tous les participants
    await manager.broadcast_to_conversation(json.dumps(call_message), conversation_id)
    
    return {
        "message": f"{call_type.capitalize()} call started",
        "call_id": call_id,
        "initiator_id": user_id,
        "call_type": call_type
    }

@app.post("/conversations/{conversation_id}/calls/end/")
async def end_call(conversation_id: int, user_id: int = Form(...), call_id: str = Form(...), db: Session = Depends(get_db)):
    """Terminer un appel"""
    # Vérifier que l'utilisateur participe à la conversation
    participant = db.query(ConversationParticipant).filter(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id
    ).first()
    
    if not participant:
        raise HTTPException(status_code=403, detail="User is not a participant of this conversation")
    
    # Créer le message de fin d'appel
    end_call_message = {
        "type": "call_ended",
        "call_id": call_id,
        "conversation_id": conversation_id,
        "ended_by": user_id,
        "timestamp": datetime.utcnow().isoformat()
    }
    
    # Diffuser à tous les participants
    await manager.broadcast_to_conversation(json.dumps(end_call_message), conversation_id)
    
    return {
        "message": "Call ended",
        "call_id": call_id,
        "ended_by": user_id
    }

# 5. GESTION DES FICHIERS MÉDIAS
@app.get("/media/{filename}")
def get_media_file(filename: str):
    """Récupérer un fichier média"""
    file_path = MEDIA_DIR / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(file_path))

@app.get("/conversations/{conversation_id}/media/")
def get_conversation_media(conversation_id: int, media_type: Optional[str] = None, db: Session = Depends(get_db)):
    """Obtenir tous les fichiers médias d'une conversation"""
    query = db.query(MediaMessage).filter(MediaMessage.conversation_id == conversation_id)
    
    if media_type:
        query = query.filter(MediaMessage.file_type == media_type)
    
    media_files = query.order_by(MediaMessage.sent_at).all()
    
    result = []
    for media in media_files:
        sender = db.query(User).filter(User.id == media.sender_id).first()
        result.append({
            "id": media.id,
            "sender_id": media.sender_id,
            "sender_username": sender.username if sender else "Unknown",
            "file_type": media.file_type,
            "file_name": media.file_name,
            "file_size": media.file_size,
            "file_path": f"/media/{Path(media.file_path).name}",
            "sent_at": media.sent_at
        })
    
    return result

# 6. AMÉLIORATION DU WEBRTC POUR LES APPELS
@app.websocket("/webrtc/{conversation_id}/{user_id}")
async def webrtc_endpoint(websocket: WebSocket, conversation_id: int, user_id: int):
    """WebSocket pour la signalisation WebRTC"""
    await websocket.accept()
    
    try:
        while True:
            data = await websocket.receive_text()
            # Parser le message WebRTC
            try:
                webrtc_data = json.loads(data)
                signal_type = webrtc_data.get("type", "")
                
                if signal_type in ["offer", "answer", "candidate"]:
                    # Diffuser le signal WebRTC à tous les autres participants
                    webrtc_message = {
                        "type": "webrtc_signal",
                        "signal_type": signal_type,
                        "from_user": user_id,
                        "data": webrtc_data.get("data", {}),
                        "timestamp": datetime.utcnow().isoformat()
                    }
                    
                    await manager.broadcast_to_conversation(json.dumps(webrtc_message), conversation_id)
                    
            except json.JSONDecodeError:
                await websocket.send_text("Invalid WebRTC signal format")
                
    except WebSocketDisconnect:
        # Gérer la déconnexion WebRTC
        disconnect_message = {
            "type": "webrtc_disconnect",
            "user_id": user_id,
            "timestamp": datetime.utcnow().isoformat()
        }
        await manager.broadcast_to_conversation(json.dumps(disconnect_message), conversation_id)

# ========================================
# FONCTIONNALITÉS DE L'ASSISTANT IA
# ========================================

class AISuggestionSchema(BaseModel):
    conversation_id: int
    user_id: int
    context_length: Optional[int] = 10  # Nombre de messages à analyser

class AIChatSchema(BaseModel):
    conversation_id: int
    user_id: int
    message: str

class AIConversationMonitor:
    """Surveille les conversations et fournit des suggestions IA"""
    
    def __init__(self):
        self.conversation_contexts: Dict[int, List[Dict]] = {}
    
    def add_message_to_context(self, conversation_id: int, message: Dict):
        """Ajouter un message au contexte de la conversation"""
        if conversation_id not in self.conversation_contexts:
            self.conversation_contexts[conversation_id] = []
        
        # Garder seulement les 20 derniers messages pour éviter la surcharge
        if len(self.conversation_contexts[conversation_id]) >= 20:
            self.conversation_contexts[conversation_id].pop(0)
        
        self.conversation_contexts[conversation_id].append(message)
    
    def get_conversation_context(self, conversation_id: int, length: int = 10) -> List[Dict]:
        """Obtenir le contexte de la conversation"""
        if conversation_id not in self.conversation_contexts:
            return []
        
        return self.conversation_contexts[conversation_id][-length:]

# Initialiser le moniteur IA
ai_monitor = AIConversationMonitor()

async def get_ai_suggestions(conversation_id: int, user_id: int, context_length: int = 10) -> List[str]:
    """Obtenir des suggestions de réponse de l'IA"""
    if not OPENAI_API_KEY:
        return ["⚠️ OpenAI API key not configured. Please contact the administrator."]
    
    try:
        # Obtenir le contexte de la conversation
        context = ai_monitor.get_conversation_context(conversation_id, context_length)
        
        if not context:
            return ["Commencez la conversation pour obtenir des suggestions !"]
        
        # Formater le contexte pour l'IA
        conversation_text = ""
        for msg in context:
            conversation_text += f"{msg['sender_username']}: {msg['content']}\n"
        
        # Prompt pour l'IA
        prompt = f"""Tu es un assistant de drague expert. Analyse cette conversation et propose 3 suggestions de réponse pour {context[-1]['sender_username']} pour continuer la discussion de manière engageante et naturelle.

Conversation:
{conversation_text}

Suggestions (courtes et naturelles, max 2 phrases chacune):"""

        # Appel à l'API OpenAI
        response = await openai.AsyncOpenAI().chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "Tu es un assistant conversationnel expert en drague et relations sociales. Sois naturel, engageant et respectueux."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=150,
            temperature=0.7
        )
        
        # Parser la réponse
        suggestions_text = response.choices[0].message.content
        suggestions = [s.strip() for s in suggestions_text.split('\n') if s.strip() and not s.startswith('Suggestions')]
        
        # S'assurer d'avoir exactement 3 suggestions
        while len(suggestions) < 3:
            suggestions.append("Continue la conversation naturellement !")
        
        return suggestions[:3]
        
    except Exception as e:
        print(f"Erreur IA: {e}")
        return ["Désolé, je rencontre un problème technique. Essayez à nouveau."]

async def chat_with_ai(user_id: int, message: str) -> str:
    """Discuter directement avec l'IA"""
    if not OPENAI_API_KEY:
        return "⚠️ OpenAI API key not configured. Please contact the administrator."
    
    try:
        # Obtenir le nom d'utilisateur
        db = SessionLocal()
        user = db.query(User).filter(User.id == user_id).first()
        username = user.username if user else "User"
        db.close()
        
        prompt = f"""{username} dit: "{message}"

Réponds de manière engageante, naturelle et amicale. Sois concis (1-2 phrases) et adapte-toi au ton de la conversation."""

        response = await openai.AsyncOpenAI().chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "Tu es un assistant conversationnel amical et naturel. Réponds de manière engageante et appropriée."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=100,
            temperature=0.8
        )
        
        return response.choices[0].message.content
        
    except Exception as e:
        print(f"Erreur chat IA: {e}")
        return "Désolé, je rencontre un problème technique. Essayez à nouveau."

# API pour les suggestions de l'IA
@app.post("/ai/suggestions/")
async def get_ai_suggestions_endpoint(suggestion_request: AISuggestionSchema):
    """Obtenir des suggestions de réponse de l'IA"""
    suggestions = await get_ai_suggestions(
        suggestion_request.conversation_id,
        suggestion_request.user_id,
        suggestion_request.context_length
    )
    
    return {
        "suggestions": suggestions,
        "timestamp": datetime.utcnow().isoformat()
    }

# API pour discuter avec l'IA
@app.post("/ai/chat/")
async def chat_with_ai_endpoint(chat_request: AIChatSchema):
    """Discuter directement avec l'IA"""
    response = await chat_with_ai(chat_request.user_id, chat_request.message)
    
    return {
        "response": response,
        "timestamp": datetime.utcnow().isoformat()
    }

# API pour activer/désactiver l'IA dans une conversation
@app.post("/ai/monitor/{conversation_id}/{user_id}")
async def toggle_ai_monitor(conversation_id: int, user_id: int, enable: bool = True):
    """Activer ou désactiver le monitoring IA pour un utilisateur"""
    # Vérifier que l'utilisateur participe à la conversation
    db = SessionLocal()
    participant = db.query(ConversationParticipant).filter(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id
    ).first()
    db.close()
    
    if not participant:
        raise HTTPException(status_code=403, detail="User is not a participant of this conversation")
    
    action = "activé" if enable else "désactivé"
    
    return {
        "message": f"Assistant IA {action} pour l'utilisateur {user_id}",
        "enabled": enable,
        "conversation_id": conversation_id,
        "user_id": user_id
    }

# Améliorer le WebSocket pour inclure le monitoring IA
@app.websocket("/ws/{conversation_id}/{user_id}")
async def websocket_endpoint_with_ai(websocket: WebSocket, conversation_id: int, user_id: int):
    """WebSocket amélioré avec monitoring IA"""
    # Vérifier que l'utilisateur participe à la conversation
    db = SessionLocal()
    participant = db.query(ConversationParticipant).filter(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id
    ).first()
    db.close()
    
    if not participant:
        await websocket.close(code=1008, reason="User is not a participant of this conversation")
        return
    
    await manager.connect(websocket, user_id)
    await manager.connect_to_conversation(websocket, conversation_id)
    
    try:
        while True:
            data = await websocket.receive_text()
            # Parser le message JSON
            try:
                message_data = json.loads(data)
                content = message_data.get("content", "")
                
                if content:
                    # Enregistrer le message dans la base de données
                    db = SessionLocal()
                    new_message = Message(
                        conversation_id=conversation_id,
                        sender_id=user_id,
                        content=content
                    )
                    db.add(new_message)
                    db.commit()
                    db.refresh(new_message)
                    
                    # Obtenir les informations de l'expéditeur
                    sender = db.query(User).filter(User.id == user_id).first()
                    db.close()
                    
                    # Créer le message à diffuser
                    message_to_send = {
                        "id": new_message.id,
                        "conversation_id": conversation_id,
                        "sender_id": user_id,
                        "sender_username": sender.username if sender else "Unknown",
                        "content": content,
                        "sent_at": new_message.sent_at.isoformat()
                    }
                    
                    # Ajouter le message au contexte IA
                    ai_monitor.add_message_to_context(conversation_id, message_to_send)
                    
                    # Diffuser à tous les participants de la conversation
                    await manager.broadcast_to_conversation(json.dumps(message_to_send), conversation_id)
                    
            except json.JSONDecodeError:
                await manager.send_personal_message("Invalid JSON format", websocket)
                
    except WebSocketDisconnect:
        manager.disconnect(user_id)
        await manager.broadcast_to_conversation(f"User {user_id} left the conversation", conversation_id)
