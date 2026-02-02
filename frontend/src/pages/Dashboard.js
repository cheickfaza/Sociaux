import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import './Dashboard.css';

function Dashboard() {
  const [username, setUsername] = useState('');
  const [userEmail, setUserEmail] = useState('');
  const [conversations, setConversations] = useState([]);
  const [selectedConversation, setSelectedConversation] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [messages, setMessages] = useState([]);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [isCalling, setIsCalling] = useState(false);
  const [callType, setCallType] = useState(null);
  const [isRecording, setIsRecording] = useState(false);
  const [aiSuggestions, setAiSuggestions] = useState([]);
  const [isAiActive, setIsAiActive] = useState(false);
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const navigate = useNavigate();
  const userId = localStorage.getItem('user_id');

  const loadUserData = async () => {
    try {
      const response = await fetch(`http://localhost:8000/users/${userId}`);
      if (response.ok) {
        const userData = await response.json();
        setUsername(userData.username);
        setUserEmail(userData.email);
      } else {
        throw new Error('Erreur lors du chargement des données utilisateur');
      }
    } catch (err) {
      setError('Erreur de connexion au serveur');
      console.error('Error loading user data:', err);
    }
  };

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

  useEffect(() => {
    // Vérifier si l'utilisateur est connecté
    if (!userId) {
      navigate('/login');
      return;
    }

    // Charger les informations utilisateur et conversations
    loadUserData();
    loadConversations();
  }, [userId, navigate]);

  const handleLogout = () => {
    localStorage.removeItem('user_id');
    localStorage.removeItem('username');
    localStorage.removeItem('token');
    navigate('/');
  };

  const handleConversationClick = async (conversation) => {
    setSelectedConversation(conversation);
    await loadMessages(conversation.id);
  };

  const loadMessages = async (conversationId) => {
    setMessagesLoading(true);
    try {
      const response = await fetch(`http://localhost:8000/conversations/${conversationId}/messages/`);
      if (response.ok) {
        const messagesData = await response.json();
        setMessages(messagesData);
      } else {
        throw new Error('Erreur lors du chargement des messages');
      }
    } catch (err) {
      console.error('Error loading messages:', err);
    } finally {
      setMessagesLoading(false);
    }
  };

  const handleSendMessage = async (e) => {
    e.preventDefault();
    if (!selectedConversation || !e.target.message.value.trim()) return;

    const messageContent = e.target.message.value.trim();
    
    try {
      const response = await fetch(`http://localhost:8000/conversations/${selectedConversation.id}/messages/?user_id=${userId}&content=${encodeURIComponent(messageContent)}`, {
        method: 'POST'
      });

      if (response.ok) {
        // Rafraîchir les messages après l'envoi
        await loadMessages(selectedConversation.id);
        e.target.message.value = '';
      } else {
        // Afficher l'erreur détaillée
        const errorData = await response.json();
        console.error('Backend error:', errorData);
        throw new Error(`Erreur lors de l'envoi du message: ${JSON.stringify(errorData.detail)}`);
      }
    } catch (err) {
      console.error('Error sending message:', err);
    }
  };

  // Fonctions pour les appels audio/vidéo
  const startCall = async (type) => {
    if (!selectedConversation) return;
    
    try {
      const response = await fetch(`http://localhost:8000/conversations/${selectedConversation.id}/calls/start/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: new URLSearchParams({
          user_id: userId,
          call_type: type
        })
      });

      if (response.ok) {
        setIsCalling(true);
        setCallType(type);
        // Ici vous pourriez initialiser WebRTC, mais cela nécessiterait plus de code
        alert(`${type === 'video' ? 'Appel vidéo' : 'Appel audio'} démarré !`);
      }
    } catch (err) {
      console.error('Error starting call:', err);
    }
  };

  const endCall = async () => {
    if (!selectedConversation || !isCalling) return;
    
    try {
      const response = await fetch(`http://localhost:8000/conversations/${selectedConversation.id}/calls/end/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: new URLSearchParams({
          user_id: userId,
          call_id: 'current_call' // Vous devriez gérer les ID d'appel
        })
      });

      if (response.ok) {
        setIsCalling(false);
        setCallType(null);
        alert('Appel terminé !');
      }
    } catch (err) {
      console.error('Error ending call:', err);
    }
  };

  // Fonctions pour l'enregistrement vocal
  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaRecorderRef.current = new MediaRecorder(stream);
      audioChunksRef.current = [];

      mediaRecorderRef.current.ondataavailable = (event) => {
        audioChunksRef.current.push(event.data);
      };

      mediaRecorderRef.current.onstop = async () => {
        const audioBlob = new Blob(audioChunksRef.current, { type: 'audio/webm' });
        await sendVoiceMessage(audioBlob);
      };

      mediaRecorderRef.current.start();
      setIsRecording(true);
    } catch (err) {
      console.error('Error starting recording:', err);
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
    }
  };

  const sendVoiceMessage = async (audioBlob) => {
    if (!selectedConversation) return;

    const formData = new FormData();
    formData.append('audio_file', audioBlob, 'voice-message.webm');
    formData.append('user_id', userId);

    try {
      const response = await fetch(`http://localhost:8000/conversations/${selectedConversation.id}/voice-messages/`, {
        method: 'POST',
        body: formData
      });

      if (response.ok) {
        await loadMessages(selectedConversation.id);
      }
    } catch (err) {
      console.error('Error sending voice message:', err);
    }
  };

  // Fonctions pour le partage de fichiers
  const handleFileUpload = async (event) => {
    const file = event.target.files[0];
    if (!file || !selectedConversation) return;

    const formData = new FormData();
    formData.append('file', file);
    formData.append('user_id', userId);

    try {
      const response = await fetch(`http://localhost:8000/conversations/${selectedConversation.id}/files/`, {
        method: 'POST',
        body: formData
      });

      if (response.ok) {
        await loadMessages(selectedConversation.id);
      }
    } catch (err) {
      console.error('Error uploading file:', err);
    }
  };

  // Fonctions pour l'IA
  const getAiSuggestions = async () => {
    if (!selectedConversation) return;

    try {
      const response = await fetch('http://localhost:8000/ai/suggestions/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          conversation_id: selectedConversation.id,
          user_id: parseInt(userId),
          context_length: 5
        })
      });

      if (response.ok) {
        const data = await response.json();
        setAiSuggestions(data.suggestions || []);
      }
    } catch (err) {
      console.error('Error getting AI suggestions:', err);
    }
  };

  const toggleAiMonitoring = async () => {
    if (!selectedConversation) return;

    try {
      const response = await fetch(`http://localhost:8000/ai/monitor/${selectedConversation.id}/${userId}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: new URLSearchParams({
          enable: !isAiActive
        })
      });

      if (response.ok) {
        setIsAiActive(!isAiActive);
        if (!isAiActive) {
          getAiSuggestions();
        }
      }
    } catch (err) {
      console.error('Error toggling AI monitoring:', err);
    }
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
    <div className="dashboard-container">
      {/* Header */}
      <header className="dashboard-header">
        <div className="user-info">
          <h1>Bienvenue, {username} !</h1>
          <p className="user-email">{userEmail}</p>
        </div>
        <div className="header-actions">
          <button className="btn btn-primary" onClick={() => navigate('/chat')}>
            Accéder au Chat
          </button>
          <button className="btn btn-secondary" onClick={handleLogout}>
            Se Déconnecter
          </button>
        </div>
      </header>

      {/* Main Content - WhatsApp Layout */}
      <main className="dashboard-main whatsapp-layout">
        {/* Left Panel - Conversations List */}
        <section className="conversations-panel">
          <div className="panel-header">
            <h2>Vos Conversations</h2>
            <div className="panel-actions">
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
                  className={`conversation-item ${selectedConversation?.id === conv.id ? 'active' : ''}`}
                  onClick={() => handleConversationClick(conv)}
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
                  </div>
                </div>
              ))
            )}
          </div>
        </section>

        {/* Right Panel - Chat Area */}
        <section className="chat-panel">
          {selectedConversation ? (
            <div className="chat-content">
              <div className="chat-header">
                <div className="chat-info">
                  <div className="chat-avatar">
                    {selectedConversation.is_group ? '👥' : '👤'}
                  </div>
                  <div className="chat-details">
                    <h3>{selectedConversation.name}</h3>
                    <p className="chat-status">
                      {selectedConversation.is_group ? 'Groupe' : 'Discussion privée'}
                    </p>
                  </div>
                </div>
                <div className="chat-actions">
                  <button className="btn btn-outline">Infos</button>
                  <button className="btn btn-outline">Options</button>
                </div>
              </div>
              
              <div className="chat-messages">
                {messagesLoading ? (
                  <div className="loading">Chargement des messages...</div>
                ) : messages.length === 0 ? (
                  <div className="empty-messages">
                    <div className="empty-icon">💬</div>
                    <p>Aucun message pour le moment</p>
                    <p>Soyez le premier à envoyer un message !</p>
                  </div>
                ) : (
                  messages.map((message) => (
                    <div 
                      key={message.id} 
                      className={`message ${message.user_id === parseInt(userId) ? 'message-sent' : 'message-received'}`}
                    >
                      <div className="message-content">
                        <p>{message.content}</p>
                        <span className="message-time">
                          {message.created_at ? new Date(message.created_at).toLocaleTimeString('fr-FR', { 
                            hour: '2-digit', 
                            minute: '2-digit' 
                          }) : 'Maintenant'}
                        </span>
                      </div>
                    </div>
                  ))
                )}
              </div>
              
              <div className="chat-input">
                <div className="input-actions">
                  {/* Boutons d'appel */}
                  <button 
                    className="action-btn call-btn" 
                    onClick={() => startCall('audio')}
                    disabled={isCalling}
                    title="Appel audio"
                  >
                    📞
                  </button>
                  <button 
                    className="action-btn video-btn" 
                    onClick={() => startCall('video')}
                    disabled={isCalling}
                    title="Appel vidéo"
                  >
                    📹
                  </button>
                  
                  {/* Bouton d'enregistrement vocal */}
                  <button 
                    className={`action-btn voice-btn ${isRecording ? 'recording' : ''}`}
                    onMouseDown={startRecording}
                    onMouseUp={stopRecording}
                    onMouseLeave={stopRecording}
                    title="Enregistrement vocal (appuyez et maintenez)"
                  >
                    🎤
                  </button>
                  
                  {/* Bouton IA */}
                  <button 
                    className={`action-btn ai-btn ${isAiActive ? 'active' : ''}`}
                    onClick={toggleAiMonitoring}
                    title={isAiActive ? "Désactiver l'IA" : "Activer l'IA"}
                  >
                    🤖
                  </button>
                  
                  {/* Zone de glisser-déposer pour les fichiers */}
                  <label className="action-btn file-btn" title="Partager un fichier">
                    📎
                    <input 
                      type="file" 
                      onChange={handleFileUpload}
                      style={{ display: 'none' }}
                    />
                  </label>
                </div>

                <form onSubmit={handleSendMessage} className="input-container">
                  <input 
                    type="text" 
                    name="message"
                    placeholder="Tapez votre message..." 
                  />
                  <button type="submit" className="send-btn">➤</button>
                </form>

                {/* Suggestions IA */}
                {aiSuggestions.length > 0 && (
                  <div className="ai-suggestions">
                    <h4>Suggestions de l'IA :</h4>
                    {aiSuggestions.map((suggestion, index) => (
                      <button 
                        key={index}
                        className="suggestion-btn"
                        onClick={() => {
                          const input = document.querySelector('input[name="message"]');
                          input.value = suggestion;
                          input.focus();
                        }}
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="chat-placeholder">
              <div className="placeholder-content">
                <div className="placeholder-icon">📱</div>
                <h2>Bienvenue sur Sociaux Chat</h2>
                <p>Sélectionnez une conversation à gauche pour commencer à discuter</p>
                <div className="placeholder-actions">
                  <button className="btn btn-primary" onClick={() => navigate('/new-chat')}>
                    Nouvelle Discussion
                  </button>
                  <button className="btn btn-outline" onClick={() => navigate('/new-group')}>
                    Nouveau Groupe
                  </button>
                </div>
              </div>
            </div>
          )}
        </section>
      </main>

      {/* Footer */}
      <footer className="dashboard-footer">
        <p>Mini Réseau Social - Développé avec React & FastAPI</p>
      </footer>
    </div>
  );
}

export default Dashboard;