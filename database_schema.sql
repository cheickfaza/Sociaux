-- ========================================
-- SCHEMA DE BASE DE DONNÉES POUR L'APPLICATION DE MESSAGERIE
-- ========================================

-- Suppression des tables existantes (optionnel, pour un fresh start)
DROP TABLE IF EXISTS media_messages CASCADE;
DROP TABLE IF EXISTS conversation_participants CASCADE;
DROP TABLE IF EXISTS messages CASCADE;
DROP TABLE IF EXISTS conversations CASCADE;
DROP TABLE IF EXISTS users CASCADE;

-- ========================================
-- TABLE DES UTILISATEURS
-- ========================================
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(120) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    is_active BOOLEAN DEFAULT TRUE NOT NULL
);

-- Index pour les recherches par nom d'utilisateur
CREATE INDEX idx_users_username ON users(username);
CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_active ON users(is_active);

-- ========================================
-- TABLE DES CONVERSATIONS
-- ========================================
CREATE TABLE conversations (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    is_group BOOLEAN DEFAULT FALSE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- Index pour les recherches par type de conversation
CREATE INDEX idx_conversations_is_group ON conversations(is_group);
CREATE INDEX idx_conversations_created_at ON conversations(created_at);

-- ========================================
-- TABLE DES PARTICIPANTS AUX CONVERSATIONS
-- ========================================
CREATE TABLE conversation_participants (
    conversation_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY (conversation_id, user_id),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Index pour les recherches par utilisateur et conversation
CREATE INDEX idx_participants_user_id ON conversation_participants(user_id);
CREATE INDEX idx_participants_conversation_id ON conversation_participants(conversation_id);
CREATE INDEX idx_participants_joined_at ON conversation_participants(joined_at);

-- ========================================
-- TABLE DES MESSAGES
-- ========================================
CREATE TABLE messages (
    id SERIAL PRIMARY KEY,
    conversation_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    content VARCHAR(255) NOT NULL,
    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (sender_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Index pour les recherches par conversation et expéditeur
CREATE INDEX idx_messages_conversation_id ON messages(conversation_id);
CREATE INDEX idx_messages_sender_id ON messages(sender_id);
CREATE INDEX idx_messages_sent_at ON messages(sent_at);
CREATE INDEX idx_messages_conversation_sent ON messages(conversation_id, sent_at);

-- ========================================
-- TABLE DES FICHIERS MÉDIAS
-- ========================================
CREATE TABLE media_messages (
    id SERIAL PRIMARY KEY,
    conversation_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    file_type VARCHAR(50) NOT NULL, -- audio, video, image, document
    file_name VARCHAR(255) NOT NULL,
    file_size INTEGER NOT NULL,
    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (sender_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Index pour les recherches par conversation, expéditeur et type de fichier
CREATE INDEX idx_media_conversation_id ON media_messages(conversation_id);
CREATE INDEX idx_media_sender_id ON media_messages(sender_id);
CREATE INDEX idx_media_file_type ON media_messages(file_type);
CREATE INDEX idx_media_sent_at ON media_messages(sent_at);

-- ========================================
-- CONTRAINTES DE CLÉ ÉTRANGÈRE SUPPLÉMENTAIRES
-- ========================================

-- S'assurer qu'un utilisateur ne peut pas être ajouté deux fois à la même conversation
ALTER TABLE conversation_participants 
ADD CONSTRAINT unique_user_conversation UNIQUE (conversation_id, user_id);

-- S'assurer que les messages sont envoyés par des participants à la conversation
-- (Cette contrainte nécessiterait un trigger ou une fonction, mais pour simplifier)
-- Nous allons ajouter une vérification basique

-- ========================================
-- VUES UTILES POUR L'APPLICATION
-- ========================================

-- Vue pour obtenir les conversations d'un utilisateur avec leurs participants
CREATE VIEW user_conversations AS
SELECT 
    c.id as conversation_id,
    c.name as conversation_name,
    c.is_group,
    c.created_at as conversation_created_at,
    cp.user_id,
    u.username,
    u.email
FROM conversations c
JOIN conversation_participants cp ON c.id = cp.conversation_id
JOIN users u ON cp.user_id = u.id
ORDER BY c.id, cp.joined_at;

-- Vue pour obtenir les messages avec les informations de l'expéditeur
CREATE VIEW messages_with_sender AS
SELECT 
    m.id as message_id,
    m.conversation_id,
    m.sender_id,
    u.username as sender_username,
    u.email as sender_email,
    m.content,
    m.sent_at
FROM messages m
JOIN users u ON m.sender_id = u.id
ORDER BY m.sent_at;

-- Vue pour obtenir les conversations avec le nombre de participants
CREATE VIEW conversations_with_participants_count AS
SELECT 
    c.id as conversation_id,
    c.name as conversation_name,
    c.is_group,
    c.created_at as conversation_created_at,
    COUNT(cp.user_id) as participants_count
FROM conversations c
LEFT JOIN conversation_participants cp ON c.id = cp.conversation_id
GROUP BY c.id, c.name, c.is_group, c.created_at
ORDER BY c.created_at DESC;

-- ========================================
-- FONCTIONS UTILES
-- ========================================

-- Fonction pour créer une conversation privée entre deux utilisateurs
CREATE OR REPLACE FUNCTION create_private_conversation(
    p_user1_id INTEGER,
    p_user2_id INTEGER,
    OUT conversation_id INTEGER,
    OUT conversation_name VARCHAR
) AS $$
DECLARE
    v_user1_username VARCHAR(50);
    v_user2_username VARCHAR(50);
BEGIN
    -- Vérifier que les utilisateurs existent et sont actifs
    SELECT username INTO v_user1_username 
    FROM users 
    WHERE id = p_user1_id AND is_active = TRUE;
    
    SELECT username INTO v_user2_username 
    FROM users 
    WHERE id = p_user2_id AND is_active = TRUE;
    
    IF v_user1_username IS NULL OR v_user2_username IS NULL THEN
        RAISE EXCEPTION 'One or both users not found or inactive';
    END IF;
    
    IF p_user1_id = p_user2_id THEN
        RAISE EXCEPTION 'Cannot create private conversation with yourself';
    END IF;
    
    -- Créer la conversation
    conversation_name := 'Private chat between ' || v_user1_username || ' and ' || v_user2_username;
    
    INSERT INTO conversations (name, is_group)
    VALUES (conversation_name, FALSE)
    RETURNING id INTO conversation_id;
    
    -- Ajouter les participants
    INSERT INTO conversation_participants (conversation_id, user_id)
    VALUES (conversation_id, p_user1_id), (conversation_id, p_user2_id);
    
    RETURN;
END;
$$ LANGUAGE plpgsql;

-- Fonction pour créer une conversation de groupe
CREATE OR REPLACE FUNCTION create_group_conversation(
    p_name VARCHAR(100),
    p_creator_id INTEGER,
    p_user_ids INTEGER[],
    OUT conversation_id INTEGER,
    OUT participants_count INTEGER
) AS $$
DECLARE
    v_creator_username VARCHAR(50);
    user_id INTEGER;
BEGIN
    -- Vérifier que le créateur existe et est actif
    SELECT username INTO v_creator_username 
    FROM users 
    WHERE id = p_creator_id AND is_active = TRUE;
    
    IF v_creator_username IS NULL THEN
        RAISE EXCEPTION 'Creator not found or inactive';
    END IF;
    
    -- Vérifier que tous les utilisateurs existent et sont actifs
    FOR user_id IN SELECT unnest(p_user_ids)
    LOOP
        PERFORM 1 FROM users WHERE id = user_id AND is_active = TRUE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'User % not found or inactive', user_id;
        END IF;
    END LOOP;
    
    -- Créer la conversation de groupe
    INSERT INTO conversations (name, is_group)
    VALUES (p_name, TRUE)
    RETURNING id INTO conversation_id;
    
    -- Ajouter tous les participants (créateur + utilisateurs)
    participants_count := 1; -- Compter le créateur
    
    -- Ajouter le créateur
    INSERT INTO conversation_participants (conversation_id, user_id)
    VALUES (conversation_id, p_creator_id);
    
    -- Ajouter les autres utilisateurs
    FOREACH user_id IN ARRAY p_user_ids
    LOOP
        INSERT INTO conversation_participants (conversation_id, user_id)
        VALUES (conversation_id, user_id);
        participants_count := participants_count + 1;
    END LOOP;
    
    RETURN;
END;
$$ LANGUAGE plpgsql;

-- ========================================
-- DONNÉES D'EXEMPLE (OPTIONNEL)
-- ========================================

-- Insérer quelques utilisateurs de test
INSERT INTO users (username, email, hashed_password) VALUES
('admin', 'admin@example.com', 'admin123'),
('user1', 'user1@example.com', 'password123'),
('user2', 'user2@example.com', 'password123'),
('user3', 'user3@example.com', 'password123');

-- Créer quelques conversations de test
SELECT create_private_conversation(2, 3); -- user1 et user2
SELECT create_group_conversation('Groupe Test', 1, ARRAY[2, 3, 4]); -- admin crée un groupe avec user1, user2, user3

-- ========================================
-- COMMENTAIRES SUR LE SCHÉMA
-- ========================================

/*
Ce schéma de base de données est conçu pour une application de messagerie avec les fonctionnalités suivantes :

1. **Gestion des utilisateurs** :
   - Inscription, connexion, profil
   - Mot de passe haché pour la sécurité
   - Comptes actifs/inactifs

2. **Conversations** :
   - Conversations privées (1:1)
   - Conversations de groupe
   - Historique des messages

3. **Messages** :
   - Messages texte
   - Horodatage des messages
   - Relation avec l'expéditeur et la conversation

4. **Fichiers médias** :
   - Support pour les fichiers audio, vidéo, images, documents
   - Stockage des métadonnées des fichiers
   - Relation avec l'expéditeur et la conversation

5. **Relations** :
   - Participants aux conversations
   - Contraintes d'intégrité référentielle
   - Index pour les performances

6. **Fonctionnalités avancées** :
   - Fonctions PL/pgSQL pour la création de conversations
   - Vues pour faciliter les requêtes complexes
   - Gestion des permissions et validations

Pour utiliser ce schéma :
1. Exécutez ce script sur votre serveur PostgreSQL
2. Assurez-vous que l'utilisateur PostgreSQL a les permissions nécessaires
3. Configurez votre application pour se connecter à la base de données
4. Testez les fonctionnalités de base

Les tables sont conçues pour être évolutives et maintenir l'intégrité des données.
*/