import React, { useState, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import './Chat.css';

function Chat() {
  const [conversations, setConversations] = useState([]);
  const [users, setUsers] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const navigate = useNavigate();
  const userId = localStorage.getItem('user_id');

  useEffect(() => {
    if (!userId) {
      navigate('/login');
      return;
    }
    
    loadConversations();
    loadUsers();
  }, [userId, navigate]);

  const loadConversations = async () => {
    try {
      const response = await fetch(`http://localhost:8000/users/${userId}/conversations/`);
      if (response.ok) {
        const convData = await response.json();
        setConversations(convData);
      } else {
        throw new Error('Erreur lors du chargement des conversations');
      }
    } catch (err) {
      setError('Erreur de connexion au serveur');
      console.error('Error loading conversations:', err);
    } finally {
      setIsLoading(false);
    }
  };

  const loadUsers = async () => {
    try {
      const response = await fetch(`http://localhost:8000/users/active/`);
      if (response.ok) {
        const usersData = await response.json();
        // Filtrer l'utilisateur connecté
        const filteredUsers = usersData.filter(user => user.id !== parseInt(userId));
        setUsers(filteredUsers);
      } else {
        throw new Error('Erreur lors du chargement des utilisateurs');
      }
    } catch (err) {
      console.error('Error loading users:', err);
    }
  };

  const searchUsers = async (query) => {
    if (query.length < 2) {
      loadUsers();
      return;
    }
    
    try {
      const response = await fetch(`http://localhost:8000/users/search/?username=${query}`);
      if (response.ok) {
        const searchData = await response.json();
        setUsers(searchData);
      }
    } catch (err) {
      console.error('Error searching users:', err);
    }
  };

  const createPrivateConversation = async (user2Id, user2Name) => {
    try {
      const response = await fetch('http://localhost:8000/conversations/private/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          user1_id: parseInt(userId),
          user2_id: user2Id
        })
      });

      if (response.ok) {
        const data = await response.json();
        alert(`Conversation privée créée avec ${user2Name}`);
        loadConversations(); // Recharger les conversations
        navigate(`/chat/${data.conversation_id}`);
      } else {
        throw new Error('Erreur lors de la création de la conversation');
      }
    } catch (err) {
      setError('Erreur lors de la création de la conversation');
      console.error('Error creating private conversation:', err);
    }
  };

  const createGroupConversation = async (name, participantIds) => {
    try {
      const response = await fetch('http://localhost:8000/conversations/group/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          name: name,
          creator_id: parseInt(userId),
          user_ids: participantIds
        })
      });

      if (response.ok) {
        const data = await response.json();
        alert(`Groupe créé: ${data.conversation_name}`);
        loadConversations(); // Recharger les conversations
        navigate(`/chat/${data.conversation_id}`);
      } else {
        throw new Error('Erreur lors de la création du groupe');
      }
    } catch (err) {
      setError('Erreur lors de la création du groupe');
      console.error('Error creating group conversation:', err);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('user_id');
    localStorage.removeItem('username');
    localStorage.removeItem('token');
    navigate('/');
  };

  const formatLastMessageDate = (dateString) => {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now - date;
    const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24));
    const diffHours = Math.floor(diffMs / (1000 * 60 * 60));
    const diffMinutes = Math.floor(diffMs / (1000 * 60));

    if (diffDays > 0) {
      return date.toLocaleDateString('fr-FR');
    } else if (diffHours > 0) {
      return `${diffHours}h ago`;
    } else if (diffMinutes > 0) {
      return `${diffMinutes}m ago`;
    } else {
      return 'Now';
    }
  };

  return (
    <div className="chat-container">
      {/* Header */}
      <header className="chat-header">
        <div className="header-left">
          <h1>Messages</h1>
          <p className="header-subtitle">Votre messagerie privée</p>
        </div>
        <div className="header-actions">
          <button className="btn btn-primary" onClick={() => navigate('/dashboard')}>
            Dashboard
          </button>
          <button className="btn btn-outline" onClick={() => navigate('/friends')}>
            Amis
          </button>
          <button className="btn btn-secondary" onClick={handleLogout}>
            Déconnexion
          </button>
        </div>
      </header>

      {/* Search Bar */}
      <div className="search-section">
        <div className="search-box">
          <input
            type="text"
            placeholder="Rechercher un ami..."
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              searchUsers(e.target.value);
            }}
          />
          <button className="search-btn">🔍</button>
        </div>
      </div>

      <div className="chat-main">
        {/* Conversations List */}
        <section className="conversations-section">
          <div className="section-header">
            <h2>Vos Conversations</h2>
            <div className="conversations-actions">
              <button className="btn btn-outline" onClick={() => navigate('/new-chat')}>
                Nouvelle Discussion
              </button>
              <button className="btn btn-outline" onClick={() => navigate('/new-group')}>
                Nouveau Groupe
              </button>
            </div>
          </div>

          <div className="conversations-list">
            {isLoading ? (
              <div className="loading">Chargement des conversations...</div>
            ) : error ? (
              <div className="error-message">{error}</div>
            ) : conversations.length === 0 ? (
              <div className="empty-state">
                <div className="empty-icon">💬</div>
                <p>Aucune conversation pour le moment</p>
                <p>Créez une nouvelle discussion pour commencer à discuter !</p>
              </div>
            ) : (
              conversations.map((conv) => (
                <div 
                  key={conv.id} 
                  className="conversation-item"
                  onClick={() => navigate(`/chat/${conv.id}`)}
                >
                  <div className="conversation-avatar">
                    {conv.is_group ? '👥' : '👤'}
                  </div>
                  <div className="conversation-info">
                    <h3>{conv.name}</h3>
                    <p className="conversation-type">
                      {conv.is_group ? 'Groupe' : 'Discussion privée'}
                    </p>
                  </div>
                  <div className="conversation-meta">
                    <span className="conversation-date">
                      {formatLastMessageDate(conv.created_at || new Date().toISOString())}
                    </span>
                    <span className="conversation-arrow">→</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>

        {/* Quick Actions */}
        <section className="quick-actions">
          <h2>Actions Rapides</h2>
          <div className="actions-grid">
            <button className="action-card" onClick={() => navigate('/new-chat')}>
              <div className="action-icon">➕</div>
              <h3>Nouvelle Discussion</h3>
              <p>Discuter en privé avec un ami</p>
            </button>
            <button className="action-card" onClick={() => navigate('/new-group')}>
              <div className="action-icon">👥</div>
              <h3>Nouveau Groupe</h3>
              <p>Créer un groupe avec plusieurs amis</p>
            </button>
            <button className="action-card" onClick={() => navigate('/friends')}>
              <div className="action-icon"> друз</div>
              <h3>Gérer les Amis</h3>
              <p>Ajouter et gérer vos contacts</p>
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}

export default Chat;