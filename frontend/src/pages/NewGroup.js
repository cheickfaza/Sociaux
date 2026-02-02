import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import './NewGroup.css';

function NewGroup() {
  const [users, setUsers] = useState([]);
  const [selectedUsers, setSelectedUsers] = useState([]);
  const [groupName, setGroupName] = useState('');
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

  const createGroupConversation = async () => {
    if (!groupName.trim()) {
      setError('Veuillez saisir un nom pour le groupe');
      return;
    }

    if (selectedUsers.length === 0) {
      setError('Veuillez sélectionner au moins un ami');
      return;
    }

    try {
      const response = await fetch('http://localhost:8000/conversations/group/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          name: groupName,
          creator_id: parseInt(userId),
          user_ids: selectedUsers.map(u => u.id)
        })
      });

      if (response.ok) {
        const data = await response.json();
        alert(`Groupe créé: ${data.conversation_name}`);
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

  return (
    <div className="new-group-container">
      {/* Header */}
      <header className="new-group-header">
        <div className="header-left">
          <h1>Nouveau Groupe</h1>
          <p className="header-subtitle">Créez un groupe avec vos amis</p>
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

      <div className="new-group-main">
        {/* Group Info Form */}
        <section className="group-info-section">
          <div className="section-header">
            <h2>Informations du Groupe</h2>
            <p className="section-subtitle">Configurez votre nouveau groupe</p>
          </div>

          <div className="group-form">
            <div className="form-group">
              <label htmlFor="groupName">Nom du Groupe</label>
              <input
                type="text"
                id="groupName"
                value={groupName}
                onChange={(e) => setGroupName(e.target.value)}
                placeholder="Entrez le nom du groupe"
              />
            </div>

            <div className="selected-users">
              <h3>Participants Sélectionnés ({selectedUsers.length})</h3>
              <div className="selected-list">
                {selectedUsers.length === 0 ? (
                  <p className="no-selection">Aucun participant sélectionné</p>
                ) : (
                  selectedUsers.map((user) => (
                    <div key={user.id} className="selected-user">
                      <div className="user-avatar">
                        {user.username.charAt(0).toUpperCase()}
                      </div>
                      <span className="user-name">{user.username}</span>
                      <button 
                        className="remove-btn"
                        onClick={() => toggleUserSelection(user)}
                      >
                        ✕
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>

            {error && (
              <div className="error-message">
                {error}
              </div>
            )}

            <div className="form-actions">
              <button 
                className="btn btn-primary"
                onClick={createGroupConversation}
                disabled={isLoading}
              >
                Créer le Groupe
              </button>
              <button 
                className="btn btn-outline"
                onClick={() => navigate('/chat')}
              >
                Annuler
              </button>
            </div>
          </div>
        </section>

        {/* Users Selection */}
        <section className="users-selection-section">
          <div className="section-header">
            <h2>Sélectionner les Participants</h2>
            <p className="section-subtitle">Choisissez les amis à ajouter au groupe</p>
          </div>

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
              users.map((user) => {
                const isSelected = selectedUsers.some(u => u.id === user.id);
                return (
                  <div 
                    key={user.id} 
                    className={`user-card ${isSelected ? 'selected' : ''}`}
                    onClick={() => toggleUserSelection(user)}
                  >
                    <div className="user-avatar">
                      {user.username.charAt(0).toUpperCase()}
                    </div>
                    <div className="user-info">
                      <h3>{user.username}</h3>
                      <p className="user-email">{user.email}</p>
                      <p className="user-status">En ligne</p>
                    </div>
                    <div className="user-selection">
                      <div className={`checkbox ${isSelected ? 'checked' : ''}`}>
                        {isSelected && '✓'}
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </section>

        {/* Quick Actions */}
        <section className="quick-actions">
          <h2>Actions Rapides</h2>
          <div className="actions-grid">
            <button className="action-card" onClick={() => navigate('/new-chat')}>
              <div className="action-icon">💬</div>
              <h3>Nouvelle Discussion</h3>
              <p>Discuter en privé avec un ami</p>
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

export default NewGroup;