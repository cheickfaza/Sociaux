import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import './NewChat.css';

function NewChat() {
  const [users, setUsers] = useState([]);
  const [selectedUsers, setSelectedUsers] = useState([]);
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
    
    loadUsers();
  }, [userId, navigate]);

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
      setError('Erreur de connexion au serveur');
      console.error('Error loading users:', err);
    } finally {
      setIsLoading(false);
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

  const toggleUserSelection = (user) => {
    setSelectedUsers(prev => {
      const isSelected = prev.some(u => u.id === user.id);
      if (isSelected) {
        return prev.filter(u => u.id !== user.id);
      } else {
        return [...prev, user];
      }
    });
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
        alert(`Discussion privée créée avec ${user2Name}`);
        navigate(`/chat/${data.conversation_id}`);
      } else {
        throw new Error('Erreur lors de la création de la conversation');
      }
    } catch (err) {
      setError('Erreur lors de la création de la conversation');
      console.error('Error creating private conversation:', err);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('user_id');
    localStorage.removeItem('username');
    localStorage.removeItem('token');
    navigate('/');
  };

  return (
    <div className="new-chat-container">
      {/* Header */}
      <header className="new-chat-header">
        <div className="header-left">
          <h1>Nouvelle Discussion</h1>
          <p className="header-subtitle">Choisissez un ami pour discuter en privé</p>
        </div>
        <div className="header-actions">
          <button className="btn btn-primary" onClick={() => navigate('/friends')}>
            Mes Amis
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

      <div className="new-chat-main">
        {/* Users List */}
        <section className="users-section">
          <div className="section-header">
            <h2>Tous les Utilisateurs</h2>
            <p className="section-subtitle">Sélectionnez un utilisateur pour commencer une discussion</p>
          </div>

          <div className="users-list">
            {isLoading ? (
              <div className="loading">Chargement des utilisateurs...</div>
            ) : error ? (
              <div className="error-message">{error}</div>
            ) : users.length === 0 ? (
              <div className="empty-state">
                <div className="empty-icon">👥</div>
                <p>Aucun utilisateur trouvé</p>
                <p>Essayez une autre recherche ou attendez que d'autres utilisateurs s'inscrivent</p>
              </div>
            ) : (
              users.map((user) => (
                <div key={user.id} className="user-card">
                  <div className="user-avatar">
                    {user.username.charAt(0).toUpperCase()}
                  </div>
                  <div className="user-info">
                    <h3>{user.username}</h3>
                    <p className="user-email">{user.email}</p>
                    <p className="user-status">En ligne</p>
                  </div>
                  <div className="user-actions">
                    <button 
                      className="btn btn-primary"
                      onClick={() => createPrivateConversation(user.id, user.username)}
                    >
                      Discuter
                    </button>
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
            <button className="action-card" onClick={() => navigate('/new-group')}>
              <div className="action-icon">👥</div>
              <h3>Créer un Groupe</h3>
              <p>Discutez avec plusieurs amis en même temps</p>
            </button>
            <button className="action-card" onClick={() => navigate('/chat')}>
              <div className="action-icon">💬</div>
              <h3>Voir les Messages</h3>
              <p>Retour à votre messagerie</p>
            </button>
            <button className="action-card" onClick={() => navigate('/friends')}>
              <div className="action-icon"> друз</div>
              <h3>Voir les Amis</h3>
              <p>Gérer votre liste de contacts</p>
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}

export default NewChat;