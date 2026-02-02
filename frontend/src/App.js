import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import './App.css';
import Login from './pages/Login';
import Signup from './pages/Signup';
import Dashboard from './pages/Dashboard';
import Chat from './pages/Chat';
import Friends from './pages/Friends';
import NewChat from './pages/NewChat';
import NewGroup from './pages/NewGroup';

function App() {
  const [isDarkMode, setIsDarkMode] = useState(false);

  // Check for saved theme preference or default to light mode
  useEffect(() => {
    const savedTheme = localStorage.getItem('theme');
    if (savedTheme === 'dark') {
      setIsDarkMode(true);
      document.body.classList.add('dark-theme');
    }
  }, []);

  const toggleTheme = () => {
    setIsDarkMode(!isDarkMode);
    if (!isDarkMode) {
      document.body.classList.add('dark-theme');
      localStorage.setItem('theme', 'dark');
    } else {
      document.body.classList.remove('dark-theme');
      localStorage.setItem('theme', 'light');
    }
  };

  return (
    <Router>
      <div className="App">
        <div className="theme-toggle">
          <button 
            className="theme-btn" 
            onClick={toggleTheme}
            aria-label={isDarkMode ? "Switch to light mode" : "Switch to dark mode"}
          >
            {isDarkMode ? "☀️" : "🌙"}
          </button>
        </div>
        
        <Routes>
          <Route path="/" element={<WelcomePage />} />
          <Route path="/login" element={<Login />} />
          <Route path="/signup" element={<Signup />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/chat" element={<Chat />} />
          <Route path="/chat/:conversationId" element={<Chat />} />
          <Route path="/friends" element={<Friends />} />
          <Route path="/new-chat" element={<NewChat />} />
          <Route path="/new-group" element={<NewGroup />} />
        </Routes>
      </div>
    </Router>
  );
}

function WelcomePage() {
  return (
    <div className="welcome-container">
      <div className="welcome-content">
        <h1 className="welcome-title">Bienvenue sur Sociaux</h1>
        <p className="welcome-subtitle">Votre mini réseau social pour échanger et partager</p>
        
        <div className="button-group">
          <button className="btn btn-primary" onClick={() => window.location.href = '/login'}>
            Se Connecter
          </button>
          <button className="btn btn-secondary" onClick={() => window.location.href = '/signup'}>
            Créer un Compte
          </button>
        </div>
      </div>
    </div>
  );
}


export default App;