# Architecture et Guide de Déploiement — Vidéosurveillance TocManager

| Attribut | Détail |
| :--- | :--- |
| **Système** | Module Vidéosurveillance Hybride Edge + Cloud TocManager |
| **Périmètre couvert** | Stack Edge (`MediaMTX`, `Frigate`, `Mosquitto`, `EdgeAgentWorker`), Backend `FastAPI` + PostgreSQL RLS, Stockage S3/R2, Analyse VLM (`Gemini`), Backoffice React, Application Mobile Flutter |
| **Version de référence** | `main` (`94c274a` — `TOC-047` à `TOC-061`) |
| **Date** | 2026-12-09 |
| **Public cible** | Architectes, développeurs Backend/Web/Mobile, équipes DevOps & intégrateurs terrain |

---

## 1. Vue d'ensemble et objectifs métier

### 1.1 Problématique métier en commerce de détail

Les commerces multi-magasins utilisant TocManager (caisse POS offline-first sur mobile Android/iOS, backoffice Web multi-boutiques) font face à trois besoins critiques :

1. **Lutte contre la démarque inconnue et les fraudes internes** : remises abusives en caisse, ventes annulées après encaissement, écarts de clôture Z, sorties de caisse hors horaires ou intrusions en réserve.
2. **Preuve vidéo contextualisée** : retrouver instantanément la séquence vidéo exacte associée à une vente, une session de caisse ou un décaissement, sans fouiller manuellement des heures d'enregistrement NVR.
3. **Supervision à distance et temps réel** : permettre aux propriétaires et responsables autorisés de visualiser les caméras en direct (WebRTC ultra-faible latence ou HLS) depuis le backoffice Web ou l'application mobile.

### 1.2 Principes directeurs de l'architecture hybride Edge + Cloud

Plutôt que d'envoyer les flux vidéo continus (RTSP 24h/24) vers le Cloud — ce qui saturerait la bande passante montante des magasins, exposerait les caméras IP sur Internet et générerait des coûts de stockage prohibitifs — TocManager adopte une **architecture hybride Edge + Cloud** :

- **Traitement continu local (Edge Boutique)** : un mini-PC ou serveur Docker local ingère les flux RTSP des caméras sur le réseau privé du magasin, effectue la détection d'objets locale (`Frigate` + `Mosquitto`) et conserve un buffer vidéo court.
- **Zéro port entrant sur les boutiques** : l'agent Python (`EdgeAgentWorker`) initie uniquement des connexions HTTPS **sortantes** vers l'API Cloud TocManager (`GET /edge/clip-requests`, `POST /edge/heartbeat`, `POST /edge/events`). Aucune ouverture de port (port forwarding) n'est requise sur le routeur du magasin pour les alertes et l'extraction de clips.
- **Upload sélectif par événement** : seuls les courts clips MP4 (`±10s` pour une alerte Edge ou `±15s` configurable par défaut pour une corrélation POS, plafonnés à `50 Mo`) sont extraits et téléversés vers le Cloud.
- **Double déclenchement complémentaire** :
  - **Corrélation POS -> Cloud -> Edge** : une action sensible en caisse crée un `VideoEvent` et une `ClipRequest` tirée ensuite par l'agent local.
  - **Détection Edge -> Cloud** : Frigate publie un événement MQTT (`frigate/events`), l'agent pousse l'événement au backend puis extrait et upload le clip.
- **Isolation multi-tenant stricte** : chaque ligne des 4 tables de surveillance est cloisonnée par `boutique_id` via PostgreSQL Row-Level Security (`RLS`), et filtrée par `magasin_id` selon le périmètre applicatif de l'utilisateur.

---

## 2. Architecture globale et topologie réseau

### 2.1 Diagramme d'architecture globale

<!-- DIAGRAM:arch_global -->
```mermaid
flowchart TB
    subgraph STORE["Boutique Locale / Stack Edge Docker"]
        CAM["Caméras IP RTSP ou FFmpeg Loop (H.264 Baseline)"]
        MTX["MediaMTX v1.11.3 : RTSP 8554 / HLS 8888 / WebRTC 8889 / ICE 8189"]
        FRI["Frigate NVR 0.14.1 : CPU Detect & Record (:5000)"]
        MQTT["Eclipse Mosquitto 2.0 : Broker MQTT (:1883)"]
        AGENT["TocManager EdgeAgentWorker (Python 3.12 + FFmpeg)"]

        CAM -->|"RTSP TCP :8554"| MTX
        MTX -->|"RTSP pull :8554"| FRI
        FRI -->|"frigate/events (JSON)"| MQTT
        MQTT -->|"Subscribe MQTT"| AGENT
        FRI -->|"1. Clip HTTP API :5000"| AGENT
        MTX -->|"2. Capture RTSP FFmpeg"| AGENT
    end

    subgraph CLOUD["Cloud TocManager"]
        NGINX["Nginx Backoffice SPA + CSP Strict (:80 / :443)"]
        API["FastAPI Backend Uvicorn + Alembic (:8000)"]
        PG[("PostgreSQL 16 + RLS multi-tenant")]
        STORE_OBJ[("Stockage Clips : Cloudflare R2/S3 ou /app/uploads")]
        VLM["Provider VLM : Google Gemini 2.0 Flash / Mock"]

        NGINX -->|"/api/ proxy optionnel"| API
        API <-->|"SQL + SET app.current_boutique_id"| PG
        API <-->|"PutObject / Byte-Range 206"| STORE_OBJ
        API -.->|"BackgroundTasks MP4"| VLM
    end

    subgraph CLIENTS["Clients Utilisateurs"]
        WEB["Navigateur Backoffice React (Alertes + WebRTC/HLS)"]
        MOB["Application Mobile Flutter Android/iOS (Alertes + HLS)"]
    end

    AGENT -->|"HTTPS sortant (X-Edge-Token) : heartbeat, events, clip upload"| API
    MTX -.->|"Webhook HTTP Publish/Read Auth"| API
    WEB -->|"SPA HTTPS + CSP media-src"| NGINX
    WEB -->|"API REST + Clip Range 206"| API
    WEB <-->|"WebRTC WHEP :8889 ou HLS :8888"| MTX
    MOB -->|"API REST + Clip MP4"| API
    MOB -->|"HLS index.m3u8?token=..."| MTX
```

### 2.2 Inventaire des composants et ports

| Composant | Rôle principal | Image / Stack | Ports exposés / internes | Exposition recommandée |
| :--- | :--- | :--- | :--- | :--- |
| **Caméras IP / FFmpeg** | Source flux vidéo H.264 sans audio ou AAC transcodé | ONVIF/RTSP ou `jrottenberg/ffmpeg:6.1-alpine` | Sortant vers `:8554` | LAN magasin / réseau Docker interne |
| **MediaMTX** | Relais RTSP, serveur WebRTC WHEP, muxer HLS Low-Latency | `bluenviron/mediamtx:1.11.3` | `:8554` RTSP, `:8888` HLS, `:8889` WHEP, `:8189` ICE UDP/TCP, `:9997` API | `:8889`, `:8189`, `:8888` si live externe |
| **HLS Proxy** | Reverse proxy HTTP pour HLS derrière TLS/Traefik | `nginx:alpine` | `:80 -> mediamtx:8888` | HTTPS via Traefik/Caddy en démo Cloud |
| **Mosquitto** | Broker MQTT léger transportant `frigate/events` | `eclipse-mosquitto:2.0` | `:1883` TCP | Interne Docker uniquement (ou LAN sécurisé) |
| **Frigate NVR** | Détection IA locale (`person`, zones, masques) et buffer clips | `ghcr.io/blakeblackshear/frigate:0.14.1` | `:5000` HTTP UI/API, `:8554` go2rtc | LAN/VPN admin (pause possible hors test) |
| **EdgeAgentWorker** | Pont TocManager : MQTT -> API, heartbeat, polling & upload MP4 | `python:3.12-slim` + `ffmpeg` + `httpx` + `paho-mqtt` | Aucun port entrant (sortant HTTPS) | Interne Docker uniquement |
| **Backend FastAPI** | API REST, RBAC, RLS, corrélation POS, tokens JWT, VLM | `FastAPI` + `SQLAlchemy` + `Alembic` | `:8000` HTTP | HTTPS public (`api.*`) |
| **PostgreSQL** | Persistance transactionnelle & surveillance sous RLS | `postgres:16-alpine` | `:5432` TCP | Réseau privé Backend uniquement |
| **Stockage Clips** | Conservation des `.mp4` et lecture HTTP `206 Partial Content` | Cloudflare R2 / S3 ou `./uploads` | HTTPS S3 ou volume `/app/uploads` | Privé (jamais en lecture publique directe) |
| **Backoffice Web** | Interface React + Nginx durci (CSP, HSTS/TLS via proxy) | `React 18` + `Vite` + `Nginx` | `:80` interne -> HTTPS | Public (`app.*` et showcase) |
| **Mobile Flutter** | Application caisse & supervision manager/admin | `Flutter` + `Provider` + `video_player` | Client HTTPS/HLS | App mobile POS/Management |

### 2.3 Topologie déployée actuellement vs boutique physique

| Aspect | Environnement de démonstration Cloud (actuel) | Déploiement boutique physique cible |
| :--- | :--- | :--- |
| **Backend & Backoffice** | Hébergés sur serveur Production (`api.tocmanager.locarapide.com` & `app.tocmanager.locarapide.com`, `137.74.114.101`). Stockage actuellement en `storage: local` (à basculer sur R2/S3 ou volume persistant). | Identique : Backend/PostgreSQL/R2 centralisés dans le Cloud TocManager. |
| **Stack Edge Media** | Hébergée dans Coolify (`devcops.me`, `62.84.186.187`), projet `tocmanager-edge`, service `tocmanager-edge-media` (`2` boucles FFmpeg `dkr_plt_came` et `dkr_plt_came2` + `mediamtx` + `hls-proxy` + `mosquitto` + `frigate`). | Mini-PC sur site (ex. Intel N100, Docker Compose) dans chaque magasin, connecté aux caméras IP du VLAN local. |
| **Agent Edge** | Application Coolify `tocmanager-edge-agent` sur le réseau Docker `tocmanager-edge-media`, reliée à l'API Prod via `EDGE_NODE_TOKEN`. | Conteneur `edge-agent` dans le `docker compose` du mini-PC boutique. |
| **Flux Live WebRTC/HLS** | Exposés via `https://toc-edge-webrtc.devcops.me` (`:8889`), ICE `62.84.186.187:8189` et `https://toc-edge-hls.devcops.me` (`:80`). | Relais MediaMTX central ou tunnel sécurisé / reverse proxy HTTPS + authentification webhook `authHTTPAddress`. |

---

## 3. Modèle de données PostgreSQL et isolation multi-tenant (RLS)

Le schéma de surveillance est introduit par la migration Alembic `0005_surveillance_tables` (`backend/alembic/versions/0005_surveillance_tables.py`) et défini dans `backend/app/models/surveillance.py`.

### 3.1 Diagramme Entité-Relation

<!-- DIAGRAM:er_schema -->
```mermaid
erDiagram
    BOUTIQUES ||--o{ EDGE_NODES : "possède"
    MAGASINS ||--o{ EDGE_NODES : "héberge"
    BOUTIQUES ||--o{ CAMERAS : "possède"
    MAGASINS ||--o{ CAMERAS : "surveille"
    EDGE_NODES ||--o{ CAMERAS : "pilote (SET NULL)"
    BOUTIQUES ||--o{ VIDEO_EVENTS : "cloisonne"
    MAGASINS ||--o{ VIDEO_EVENTS : "concerne"
    CAMERAS ||--o{ VIDEO_EVENTS : "filme (SET NULL)"
    VENTES ||--o{ VIDEO_EVENTS : "corrèle (vente_sync_id)"
    CASH_REGISTER_SESSIONS ||--o{ VIDEO_EVENTS : "corrèle (cash_session_id)"
    DECAISSEMENTS ||--o{ VIDEO_EVENTS : "corrèle (decaissement_sync_id)"
    VIDEO_EVENTS ||--o{ CLIP_REQUESTS : "demande clip (CASCADE)"
    CAMERAS ||--o{ CLIP_REQUESTS : "extrait (CASCADE)"

    EDGE_NODES {
        string id PK
        string boutique_id FK
        string magasin_id FK
        string name
        string api_token_hash UK
        string status
        datetime last_heartbeat_at
        string firmware_version
        boolean is_active
    }

    CAMERAS {
        string id PK
        string boutique_id FK
        string magasin_id FK
        string edge_node_id FK
        string name
        string location
        string stream_key
        json zones_config
        boolean is_active
        string status
    }

    VIDEO_EVENTS {
        string id PK
        string boutique_id FK
        string magasin_id FK
        string camera_id FK
        string source
        string event_type
        string severity
        datetime started_at
        datetime ended_at
        string vente_sync_id FK
        string cash_session_id FK
        string decaissement_sync_id FK
        json metadata_json
        string clip_status
        string clip_storage_key
        text ai_summary
        int ai_confidence
        string ai_category
        string review_status
        text review_notes
        string reviewed_by_user_id FK
        datetime reviewed_at
    }

    CLIP_REQUESTS {
        string id PK
        string boutique_id FK
        string magasin_id FK
        string camera_id FK
        string video_event_id FK
        datetime window_start
        datetime window_end
        string status
        text error_message
    }
```

### 3.2 Description détaillée des tables et index

1. **`edge_nodes`** : représente un boîtier local (mini-PC) déployé dans un magasin.
   - Clé d'authentification : `api_token_hash` (SHA-256, `String(128)`, contrainte `UNIQUE` + index). Le secret en clair (`tm_edge_<boutique_id>_<urlsafe_32>`) n'est jamais persisté en base.
   - Index composite : `ix_edge_nodes_boutique_magasin` sur `(boutique_id, magasin_id)`.
   - Suppression sécurisée : en cas de suppression du boîtier, `cameras.edge_node_id` passe à `NULL` (`ondelete="SET NULL"`), préservant les caméras et l'historique des alertes.
2. **`cameras`** : déclare une caméra logique rattachée à un magasin et éventuellement à un `EdgeNode`.
   - `location` : valeurs validées par Pydantic `CameraLocation` : `caisse`, `entree`, `reserve`, `rayon`.
   - `stream_key` : identifiant de flux utilisé partout (MediaMTX path, Frigate camera key, `EdgeEventIngestRequest`). Contrainte d'unicité par boutique `uq_cameras_boutique_stream_key` sur `(boutique_id, stream_key)`. Si omis à la création, généré automatiquement sous la forme `<mag_slug>_<cam_slug>[_<hex4>]`.
   - `zones_config` : JSON réservé à la configuration de zones/ROI par caméra.
   - Index composite : `ix_cameras_boutique_magasin_loc` sur `(boutique_id, magasin_id, location)`.
3. **`video_events`** : enregistre chaque incident vidéo (corrélé au POS ou détecté par l'Edge).
   - `source` : typiquement `"pos_correlation"` ou `"edge"` (ou saisie manuelle).
   - Liens métier optionnels : `vente_sync_id` (`ventes.sync_id`), `cash_session_id` (`cash_register_sessions.id`), `decaissement_sync_id` (`decaissements.sync_id`), tous en `ondelete="SET NULL"`.
   - Statuts indépendants :
     - `clip_status` : cycle technique du fichier vidéo (`local_only`, `requested`, `uploading`, `ready`, `expired`, `failed`).
     - `review_status` : cycle de décision humaine (`pending`, `confirmed`, `false_positive`).
   - Champs IA (VLM) : `ai_summary`, `ai_confidence` (`0..100`), `ai_category` (`suspicion_vol`, `anomalie_caisse`, `intrusion`, `ras`).
   - Index : `ix_video_events_btq_mag_started` et `ix_video_events_btq_review`.
4. **`clip_requests`** : file de tâches d'extraction consommée par l'agent local.
   - Fenêtre demandée : `[window_start, window_end]` en UTC.
   - Statuts : `pending` (en attente), `completed` (upload réussi), `failed` (échec après retries, avec `error_message` limité à 1000 caractères).
   - Index : `ix_clip_requests_btq_mag_status` sur `(boutique_id, magasin_id, status)`.

### 3.3 Isolation multi-tenant via PostgreSQL Row-Level Security (RLS)

Les 4 tables (`edge_nodes`, `cameras`, `video_events`, `clip_requests`) figurent dans `TENANT_RLS_TABLES` (`backend/app/core/rls.py`). La migration `0005` exécute `build_rls_ddl()` qui active pour chaque table :

- `ALTER TABLE <table> ENABLE ROW LEVEL SECURITY;`
- `ALTER TABLE <table> FORCE ROW LEVEL SECURITY;`
- Politique `tenant_isolation_<table>` vérifiant :
  `current_setting('app.current_boutique_id', true) IS NOT NULL AND current_setting('app.current_boutique_id', true) <> '' AND boutique_id = current_setting('app.current_boutique_id', true)`

Même pour les routes publiques ou techniques qui ne passent pas par un JWT utilisateur classique (`authenticate_edge_node`, `stream_event_clip?token=...`, `authorize_mediamtx_request`), le backend extrait le `boutique_id` du token vérifié et appelle explicitement `apply_rls_boutique(db, boutique_id)` (`SELECT set_config('app.current_boutique_id', :btq_id, true)`) avant toute requête SQL.

---

## 4. Sécurité, authentification et contrôle d'accès (RBAC)

### 4.1 Matrice des rôles et permissions applicatives

Définie dans `backend/app/core/permissions.py` et appliquée sur les endpoints API ainsi que dans les interfaces Web et Mobile :

| Rôle (`User.role`) | Gestion Boîtiers `EdgeNode` | Gestion Caméras | Centre d'alertes & Clips & Revue | Visionnage Direct (`surveillance.live`) |
| :--- | :---: | :---: | :---: | :---: |
| **`owner` / `merchant`** | Complet (CRUD + rotation token) | Complet (CRUD) | Complet (lecture, lecture clip, revue) | **Oui** par défaut (`*`) |
| **`store_admin` / `admin`** | Complet (CRUD + rotation token) | Complet (CRUD) | Complet | **Oui** par défaut (`*`) |
| **`manager`** | Lecture seule (`GET /edge-nodes`) | Complet (CRUD) | Complet (`surveillance.alerts`) | **Optionnel** : uniquement si le grant `surveillance.live` est accordé via `resolve_user_permissions` |
| **`cashier`** | Refusé (`403`) | Refusé (`403`) | Refusé (`403`) | Refusé (`403`) |

> **Note sur le cloisonnement magasin** : sur `POST /cameras/{camera_id}/live-token`, le service vérifie en plus que `camera.magasin_id` appartient à `ctx.assigned_magasin_ids` si l'utilisateur a un périmètre restreint.

### 4.2 Chaîne cryptographique des identités techniques

1. **Authentification des boîtiers (`X-Edge-Token`)** :
   - Format strict : `tm_edge_<boutique_id>_<token_urlsafe_32>`.
   - `_extract_boutique_from_edge_token` extrait `boutique_id` pour initialiser le contexte RLS PostgreSQL avant la requête SQL.
   - Le token reçu est haché en SHA-256 puis comparé en temps constant via `hmac.compare_digest` aux `EdgeNode.api_token_hash` actifs de la boutique.
   - Chaque appel authentifié met à jour `last_heartbeat_at` (UTC) et bascule `EdgeNode.status = "online"`.
   - En cas de compromission, la route `POST /edge-nodes/{node_id}/rotate-token` invalide immédiatement l'ancien hash.
2. **Jetons éphémères de lecture clip (`clip_playback`)** :
   - Émis par `POST /events/{event_id}/clip-token` uniquement si l'utilisateur appartient à `SURVEILLANCE_MANAGERS` et que `clip_status == "ready"`.
   - Signés HS256 (`settings.SECRET_KEY`) avec durée de vie par défaut `300s` (`SURVEILLANCE_CLIP_TOKEN_TTL_SECONDS`, min `30s`) et claims verrouillés : `type: "clip_playback"`, `boutique_id`, `event_id`, `sub`.
   - Permet à une balise HTML5 `<video src="...">` ou à `VideoPlayerController` de streamer le MP4 en HTTP Range sans exposer le JWT session dans l'URL tout en journalisant l'action `VIDEO_CLIP_ACCESS` dans `AuditLog`.
3. **Jetons éphémères de direct vidéo (`surveillance_live`) & Webhook MediaMTX** :
   - Émis par `POST /cameras/{camera_id}/live-token` après vérification de `has_surveillance_live_access`.
   - Claims JWT : `purpose: "surveillance_live"`, `camera_id`, `stream_key`, `boutique_id`, `magasin_id`, TTL `300s`.
   - L'endpoint `POST /live/mediamtx-auth` (optionnellement protégé par l'en-tête `X-Webhook-Secret` comparé en `hmac.compare_digest` à `SURVEILLANCE_MEDIAMTX_WEBHOOK_SECRET`) autorise MediaMTX sur :
     - `action == "publish"` : exige un `edge_token` valide et vérifie que le `stream_key` est déclaré et actif pour ce boîtier (passe la caméra `online`).
     - `action in ("read", "playback")` : décode le JWT `surveillance_live`, vérifie la correspondance exacte du `stream_key` et l'état actif de la caméra sous RLS.

### 4.3 Durcissement Nginx, CSP et validation MP4

- **Content-Security-Policy Nginx (`backoffice/nginx.conf`)** : tous les 9 blocs `add_header Content-Security-Policy` (vitrine, app client, console admin) incluent impérativement **`media-src 'self' https: blob:;`** à côté de `img-src` et `connect-src`. Sans `media-src`, Firefox et les navigateurs stricts se replient sur `default-src 'self'` et bloquent le chargement cross-origin du `<video>` depuis `api.tocmanager.locarapide.com` ou les flux HLS `toc-edge-hls.devcops.me`.
- **Anti-polyglot et contrôle d'upload MP4 (`video_storage_service.py::validate_mp4_bytes`)** :
  - Rejet des fichiers vides ou supérieurs à `SURVEILLANCE_CLIP_MAX_MB` (`50 Mo` par défaut -> `HTTP 413`).
  - Liste blanche MIME : `video/mp4`, `application/octet-stream` (`HTTP 415` sinon).
  - Rejet des signatures suspectes (`MZ`, `<!doctype`, `<html`, `<script`, `<?php`, `\x7fELF`).
  - Vérification obligatoire du box ISO BMFF `ftyp` aux octets `[4:8]`.
- **Auditabilité complète** : chaque opération sensible trace un `AuditLog` (`EDGE_NODE_CREATE`, `EDGE_NODE_UPDATE`, `EDGE_NODE_ROTATE_TOKEN`, `EDGE_NODE_DELETE`, `CAMERA_CREATE`, `CAMERA_UPDATE`, `CAMERA_DELETE`, `VIDEO_CLIP_TEST_UPLOAD`, `VIDEO_CLIP_ACCESS`, `VIDEO_EVENT_REVIEW`).

---

## 5. Flux métier et séquences de bout en bout

### 5.1 Flux 1 — Corrélation automatique avec le POS

Le service `backend/app/services/video_correlation_service.py` est appelé de manière non bloquante (exceptions capturées en `warning`) par les services transactionnels (`vente_service.py`, `sale_refund_service.py`, `cash_session_service.py`, `sync_push_vente_service.py`, `sync_push_operations_service.py`).

1. **Règles et événements générés** :

| Déclencheur métier | Type `VideoEvent.event_type` | Sévérité | Condition |
| :--- | :--- | :--- | :--- |
| Vente avec remise excessive | `high_discount` | `medium` | `discount_pct >= surveillance_discount_threshold_pct` (défaut `20%`) |
| Vente hors horaires | `after_hours_sale` | `high` | Horaires ouverture/fermeture configurés et timestamp hors plage |
| Remboursement de vente | `sale_refund` | `high` | Toujours à chaque remboursement |
| Annulation / suppression vente | `sale_cancelled` | `high` | Toujours à l'annulation / suppression sync |
| Ouverture caisse hors horaires | `after_hours_cash_open` | `high` | `opened_at` hors plage configurée |
| Écart de clôture Z | `cash_discrepancy` | `high` | `abs(discrepancy) > 0.01` |
| Décaissement hors horaires | `after_hours_expense` | `high` | `decaissement` créé hors plage configurée |

2. **Sélection des caméras cibles** : `_resolve_target_cameras` sélectionne les caméras actives du magasin ayant `location == "caisse"` en priorité (sinon toutes les caméras actives du magasin).
3. **Fenêtre temporelle et idempotence** : encadrement `[event_time - padding_s, event_time + padding_s]` (`15s` par défaut via `surveillance_clip_padding_seconds`, borné `[5..120]`). Vérification d'absence de doublon sur `(boutique_id, ref_col, event_type, camera_id)` avant d'insérer `VideoEvent` + `ClipRequest(status="pending")` dans une sous-transaction `db.begin_nested()`.

### 5.2 Flux 2 — Détection locale Frigate, extraction et upload de clip

<!-- DIAGRAM:seq_alerts -->
```mermaid
sequenceDiagram
    autonumber
    participant FRI as Frigate NVR
    participant MQTT as Mosquitto (:1883)
    participant AG as EdgeAgentWorker
    participant MTX as MediaMTX RTSP (:8554)
    participant API as Backend FastAPI
    participant OBJ as Stockage R2/Local
    participant VLM as Gemini VLM (Async)

    FRI->>MQTT: Publish topic frigate/events (label=person, score, zones)
    MQTT-->>AG: FrigateMqttListener.handle_raw_payload()
    Note over AG: Filtre label/score + cooldown 30s par caméra
    AG->>API: POST /surveillance/edge/events (X-Edge-Token)
    Note over API: Déduplication external_event_id -> VideoEvent + ClipRequest (fenêtre ±10s)
    API-->>AG: 201 Created (clip_request_id)

    loop Toutes les 5s (EDGE_POLL_INTERVAL_SECONDS)
        AG->>API: GET /surveillance/edge/clip-requests
        API-->>AG: Liste [{id, stream_key, window_start, window_end}]
        AG->>FRI: 1. GET /api/{stream_key}/start/.../end/.../clip.mp4
        alt Frigate indisponible ou record=false
            AG->>MTX: 2. ffmpeg -rtsp_transport tcp -t D -c copy +faststart
            alt Échec RTSP
                AG->>AG: 3. Fallback /sample_videos/*.mp4 si configuré
            end
        end
        alt MP4 valide (signature ftyp)
            AG->>API: POST /edge/clip-requests/{id}/upload (multipart video/mp4)
            API->>OBJ: Validation ftyp + PutObject / write_bytes
            API-->>AG: 200 OK (clip_status="ready")
            API--)VLM: BackgroundTasks.add_task(analyze_video_event_clip)
            VLM-->>API: Maj ai_summary, ai_confidence, ai_category
        else Échec extraction/upload
            Note over AG: Compte tentatives (max EDGE_CLIP_MAX_RETRIES = 3)
            AG->>API: POST /edge/clip-requests/{id}/fail (au 3e échec)
            API-->>AG: VideoEvent.clip_status = "failed" + metadata.clip_error
        end
    end
```

Points clés de robustesse (issus notamment du correctif `TOC-057`) :
- **Cooldown MQTT par caméra** : `FrigateMqttListener` mémorise l'horodatage monotonic du dernier événement transmis par `stream_key` (`EDGE_EVENT_COOLDOWN_SECONDS=30`) afin d'éviter la création en rafale de dizaines d'alertes quasi-identiques sur une même scène tout en laissant passer immédiatement une autre caméra.
- **Retries d'extraction/upload** : `EdgeAgentWorker` conserve `_clip_failure_counts[req_id]` et autorise jusqu'à `EDGE_CLIP_MAX_RETRIES` (`3` par défaut) tentatives avant de déclarer un échec définitif sur `/fail`.
- **Propagation fiable de l'échec** : `fail_edge_clip_request` marque `ClipRequest.status = "failed"` et `VideoEvent.clip_status = "failed"` + `metadata_json["clip_error"]`, tout en protégeant un événement déjà passé à `"ready"`.

### 5.3 Flux 3 — Visionnage en direct (WebRTC WHEP & HLS)

<!-- DIAGRAM:seq_live -->
```mermaid
sequenceDiagram
    autonumber
    participant UI as Backoffice Web / Mobile Flutter
    participant API as Backend FastAPI
    participant MTX as MediaMTX (:8889 WHEP / :8888 HLS)

    UI->>API: POST /surveillance/cameras/{id}/live-token (JWT utilisateur)
    Note over API: Vérifie permission surveillance.live + périmètre magasin
    API-->>UI: {token, webrtc_url, hls_url, live_configured}

    alt Client Web (RTCPeerConnection disponible)
        UI->>UI: createOffer() recvonly (video + audio)
        UI->>MTX: POST webrtc_url (Content-Type: application/sdp)
        opt Webhook MediaMTX actif
            MTX->>API: POST /live/mediamtx-auth (action=read, stream_key, token)
            API-->>MTX: 200 {allowed: true}
        end
        MTX-->>UI: 201 SDP Answer + ICE candidates (port 8189/udp+tcp)
        UI-->>UI: Flux temps réel WebRTC affiché (< 1s latence)
        alt Échec WebRTC (réseau restrictif / UDP bloqué)
            UI->>MTX: Fallback GET hls_url (index.m3u8?token=...)
            MTX-->>UI: Segments Low-Latency HLS (.m4s / fMP4)
        end
    else Client Mobile Flutter
        UI->>MTX: GET hls_url (FullscreenVideoScreen paysage/portrait)
        MTX-->>UI: Flux HLS continu
    end
```

### 5.4 Cycle de vie des statuts (`clip_status` et `review_status`)

<!-- DIAGRAM:state_clip -->
```mermaid
stateDiagram-v2
    [*] --> local_only : Edge ingest (request_clip=false)
    [*] --> requested : Corrélation POS ou Edge ingest (request_clip=true)
    requested --> uploading : Optionnel si upload chunké
    requested --> ready : POST /edge/clip-requests/{id}/upload ou /clip/upload (admin)
    requested --> failed : POST /edge/clip-requests/{id}/fail (après 3 tentatives)
    uploading --> ready : Upload finalisé
    uploading --> failed : Échec final
    ready --> expired : Purge rétention (POST /events/purge-expired ou script CLI)

    state "Cycle de Revue Humaine (review_status)" as REV {
        [*] --> pending : À la création de VideoEvent
        pending --> confirmed : POST /events/{id}/review (confirmed)
        pending --> false_positive : POST /events/{id}/review (false_positive)
    }
```

---

## 6. Catalogue complet de l'API REST (`/api/v1/surveillance`)

Le backend expose **25 endpoints** répartis dans 4 routeurs enregistrés sous `/api/v1/surveillance` dans `backend/app/api/v1/api.py`.

### 6.1 Boîtiers, Caméras et Événements (`surveillance.py` — 12 endpoints)

| Méthode & Route | Auth / Rôle minimum | Description |
| :--- | :--- | :--- |
| `GET /edge-nodes` | `owner`, `store_admin`, `manager` | Liste les boîtiers de la boutique (filtre optionnel `magasin_id`). |
| `POST /edge-nodes` | `owner`, `store_admin` | Crée un boîtier et retourne **une seule fois** `plain_api_token`. |
| `PATCH /edge-nodes/{node_id}` | `owner`, `store_admin` | Modifie nom, `firmware_version` ou `is_active`. |
| `POST /edge-nodes/{node_id}/rotate-token` | `owner`, `store_admin` | Génère un nouveau token et révoque l'ancien hash immédiatement. |
| `DELETE /edge-nodes/{node_id}` | `owner`, `store_admin` | Supprime le boîtier (détache ses caméras sans les supprimer). |
| `GET /cameras` | `owner`, `store_admin`, `manager` | Liste les caméras (filtre optionnel `magasin_id`). |
| `POST /cameras` | `owner`, `store_admin`, `manager` | Déclare une caméra (`location`, `edge_node_id`, `stream_key` auto ou manuel). |
| `PATCH /cameras/{camera_id}` | `owner`, `store_admin`, `manager` | Met à jour les propriétés, affectation boîtier ou statut d'une caméra. |
| `DELETE /cameras/{camera_id}` | `owner`, `store_admin`, `manager` | Supprime une caméra. |
| `GET /events` | `owner`, `store_admin`, `manager` | Liste paginée des `VideoEvent` avec compteurs `summary` (`total`, `pending`, `confirmed`, `false_positive`) et filtres (`magasin_id`, `camera_id`, `review_status`, `event_type`). |
| `GET /events/{event_id}` | `owner`, `store_admin`, `manager` | Détail complet d'un événement vidéo. |
| `POST /events/lookup` | `owner`, `store_admin`, `manager` | Résolution groupée par lots de `vente_sync_ids`, `cash_session_ids` et `decaissement_sync_ids` pour badges contextuels dans le POS Backoffice. |

### 6.2 Clips, Streaming et Revue (`surveillance_clips.py` — 7 endpoints)

| Méthode & Route | Auth / Rôle minimum | Description |
| :--- | :--- | :--- |
| `GET /edge/clip-requests` | `X-Edge-Token` (EdgeNode) | Retourne les demandes de clips `pending` du magasin avec `camera_name` et `stream_key`. |
| `POST /edge/clip-requests/{request_id}/upload` | `X-Edge-Token` (EdgeNode) | Reçoit le MP4 multipart, valide `ftyp`, stocke, passe `clip_status = "ready"` et lance VLM si activé. |
| `POST /events/purge-expired` | `owner`, `store_admin` | Purge physique (R2/S3 ou disque) et expiration (`clip_status="expired"`) des clips plus anciens que `SURVEILLANCE_CLIP_RETENTION_DAYS` (`dry_run` supporté, trace `AuditLog`). |
| `POST /events/{event_id}/clip/upload` | `owner`, `store_admin`, `manager` | Upload manuel d'un clip MP4 de test depuis le drawer Backoffice (+ VLM si activé). |
| `POST /events/{event_id}/clip-token` | `owner`, `store_admin`, `manager` | Émet un JWT éphémère (`playback_url`, `expires_in`) et écrit `VIDEO_CLIP_ACCESS`. |
| `GET /events/{event_id}/clip` | Query `token` (`clip_playback`) ou Bearer JWT manager+ | Stream le MP4 avec support complet des en-têtes HTTP `Range` (`206 Partial Content`). |
| `POST /events/{event_id}/review` | `owner`, `store_admin`, `manager` | Enregistre la décision humaine (`confirmed` / `false_positive`) et `review_notes`. |

### 6.3 Télémétrie et Ingestion Edge (`surveillance_edge.py` — 4 endpoints)

| Méthode & Route | Auth | Description |
| :--- | :--- | :--- |
| `POST /edge/heartbeat` | `X-Edge-Token` | Met à jour `EdgeNode.firmware_version`, `last_heartbeat_at` et le statut `online`/`offline` des caméras déclarées. |
| `GET /edge/cameras` | `X-Edge-Token` | Retourne les caméras actives du magasin rattaché au boîtier. |
| `POST /edge/events` | `X-Edge-Token` | Ingère une détection locale (Frigate) avec déduplication sur `external_event_id` (scan des `100` derniers événements `edge` de la caméra) et crée une `ClipRequest` (`±10s`). |
| `POST /edge/clip-requests/{request_id}/fail` | `X-Edge-Token` | Marque la `ClipRequest` et le `VideoEvent` (sauf si déjà `ready`) en `failed` avec `clip_error`. |

### 6.4 Flux Direct et Auth MediaMTX (`surveillance_live.py` — 2 endpoints)

| Méthode & Route | Auth | Description |
| :--- | :--- | :--- |
| `POST /cameras/{camera_id}/live-token` | Manager+ avec `surveillance.live` | Retourne `{token, stream_key, webrtc_url, hls_url, expires_in, live_configured}`. |
| `POST /live/mediamtx-auth` | Webhook MediaMTX (`X-Webhook-Secret` optionnel) | Valide les flux entrants `publish` (par `edge_token`) et les lecteurs `read`/`playback` (par JWT `surveillance_live`). |

---

## 7. Stockage vidéo, streaming HTTP 206 et analyse IA (VLM)

### 7.1 Persistance objet : Cloudflare R2 / S3 vs fallback local

La sélection du backend de stockage dans `backend/app/services/storage_service.py` dépend de `is_r2_configured()` :

- **Mode Production recommandé (Cloudflare R2 / S3)** : actif dès que `S3_BUCKET`, `S3_ACCESS_KEY_ID` et `S3_SECRET_ACCESS_KEY` sont non vides. Les clips sont stockés sous la clé `boutiques/<boutique_id>/clips/<event_id>_<hex12>.mp4` avec `CacheControl="private, max-age=300"`.
- **Mode Fallback local** : écrit dans `<LOCAL_UPLOAD_DIR>/boutiques/<boutique_id>/clips/<filename>`. En production Docker sans volume persistant monté sur `/app/uploads`, chaque redéploiement recrée le conteneur avec un dossier `./uploads` vide : les événements antérieurs gardent `clip_status = "ready"` en base PostgreSQL mais `GET /events/{id}/clip` répond `404 Not Found` (comportement constaté en production le `09/12/2026` à `10:30`, prouvant la nécessité absolue soit de R2/S3, soit d'un volume persistant `/app/uploads`).

### 7.2 Streaming MP4 `206 Partial Content`

Pour permettre au lecteur HTML5 (`<video preload="metadata">`) et à `video_player` mobile d'effectuer le chargement progressif et le déplacement sur la barre temporelle (seeking) :
- `video_storage_service.py::build_clip_range_response` analyse l'en-tête `Range: bytes=start-end` (`_parse_byte_range`, gérant aussi les suffixes `bytes=-N` et retournant `416 Range Not Satisfiable` si hors bornes).
- En mode R2/S3, effectue un `head_object` suivi d'un `get_object(Range=...)` ; en mode local, lit uniquement la tranche via `fh.seek(start)`.
- Retourne `HTTP 206 Partial Content`, `Content-Type: video/mp4`, `Accept-Ranges: bytes`, `Content-Range: bytes start-end/total`, `Content-Length`, `Cache-Control: private, max-age=300`.

### 7.3 Qualification IA par Vision-Language Model (`clip_analysis_service.py`)

Lorsqu'un clip est finalisé (`post_edge_clip_upload` ou `post_admin_test_clip_upload`) et que `SURVEILLANCE_VLM_ENABLED=true` :

1. FastAPI planifie `analyze_video_event_clip(ev.id, ev.boutique_id)` en tâche de fond (`BackgroundTasks`).
2. Le worker vérifie que la taille du MP4 reste `<= SURVEILLANCE_VLM_MAX_MB` (`20 Mo` par défaut).
3. Il sélectionne le provider via `get_vlm_provider()` (`vlm_providers.py`) :
   - **`gemini`** (`GeminiVlmProvider`, défaut `gemini-2.0-flash`) : encode le MP4 en Base64 (`inlineData` `video/mp4`) vers l'API `generativelanguage.googleapis.com/v1beta/models/...:generateContent` avec `responseMimeType: "application/json"` et `temperature: 0.1`.
   - **`mock`** (`MockVlmProvider`) : réponse JSON déterministe sans appel réseau (idéal en CI ou staging sans clé API).
   - **`claude`** (`ClaudeVlmProvider`) : adaptateur réservé (lève `NotImplementedError` tant que l'extraction d'images clés n'est pas implémentée).
4. Le prompt (`build_pos_prompt`) injecte `event_type` et `metadata_json` et impose un JSON strict :
   `{"summary": "...", "confidence": 0..100, "category": "suspicion_vol|anomalie_caisse|intrusion|ras"}`.
5. `parse_vlm_response` tolère les blocs Markdown éventuels et borne `confidence` dans `[0..100]`. En cas d'erreur réseau ou JSON invalide, la fonction logge un avertissement et **ne dégrade jamais `clip_status`**.

---

## 8. Stack Edge locale et configuration avancée (Frigate & Agent)

### 8.1 Rôle de chaque conteneur de la stack Edge

- **MediaMTX (`bluenviron/mediamtx:1.11.3`)** : point de convergence vidéo unique. Reçoit les caméras en RTSP (`:8554`), alimente Frigate et l'agent d'extraction FFmpeg sans multiplier les connexions aux caméras IP, et expose le direct en WebRTC WHEP (`:8889`) et Low-Latency HLS (`:8888`).
- **Frigate (`ghcr.io/blakeblackshear/frigate:0.14.1`)** : moteur de détection d'objets (CPU `num_threads: 1` ou `2` en test, Coral EdgeTPU ou OpenVINO recommandé en production matérielle) et NVR optionnel (`record.enabled`). Publie les cycles de vie d'objets sur MQTT `frigate/events`.
- **Mosquitto (`eclipse-mosquitto:2.0`)** : broker temps réel ultra-léger (`persistence false` par défaut en Edge).
- **EdgeAgentWorker (`edge/agent/`)** : démon Python modulaire (`config.py`, `api_client.py`, `clip_extractor.py`, `frigate_bridge.py`, `worker.py`).

### 8.2 Exigences critiques d'encodage vidéo (WebRTC / Browser)

L'expérience terrain avec `MediaMTX` + navigateurs Web (Firefox/Chrome) impose trois règles strictes pour le transcodage ou les flux caméras :
1. **Profil H.264 Baseline sans B-frames (`avc1.42c01f`, `-profile:v baseline -level 3.1 -bf 0`)** : les navigateurs en WebRTC/LL-HLS rejettent ou saccadent sur des flux High profile contenant des B-frames (`ctts`).
2. **Espace colorimétrique `yuv420p`** : requis pour la compatibilité matérielle navigateur et Android `MediaCodec`.
3. **Audio absent ou Opus/AAC propre (`-an` en boucle test)** : un flux MP4 silencieux ou multi-pistes mal formé bloque la négociation SDP WHEP si la piste audio échoue.
4. **GOP régulier (`-g 25`) et `+faststart`** : pour garantir un démarrage rapide en HLS/WebRTC et le seek instantané des clips MP4 (`moov` placé en début de fichier).

### 8.3 Configuration avancée et tri des événements dans Frigate

Frigate ne comprend pas directement les notions métier POS (comme une mise en poche discrète), mais il permet de filtrer précisément **où**, **quoi** et **comment** déclencher afin d'éviter le bruit d'alertes (`frigate/config.yml` ou UI Frigate) :

1. **Définir des zones métier précises (`zones`) et obligatoires (`required_zones`)** :
   Sur les caméras sans `required_zones`, Frigate déclenche dès qu'une personne passe en arrière-plan (`frigate_zones: []`). Restreindre la remontée aux zones critiques :

```yaml
cameras:
  dkr_plt_came:
    zones:
      zone_caisse:
        coordinates: 0.15,0.25,0.85,0.25,0.85,0.95,0.15,0.95
        inertia: 4 # nombre de frames avant confirmation d'entree
        objects:
          - person
    review:
      alerts:
        required_zones:
          - zone_caisse
      detections:
        required_zones:
          - zone_caisse
```

2. **Masques de mouvement et de détection (`motion.mask` / `objects.mask`)** :
   Ignorer les rues derrière les vitrines, écrans TV, horloges ou ventilateurs afin de réduire la charge CPU et supprimer les fausses détections.
3. **Filtres géométriques et seuils (`objects.filters`)** :
   - `min_score` (`0.65`) et `threshold` (`0.72` à `0.80`) pour limiter les faux positifs.
   - `min_area` / `max_area` (en pixels) pour ignorer une silhouette lointaine dans la rue ou une ombre couvrant toute l'image.
4. **Filtrage et classification côté passerelle `edge/agent/frigate_bridge.py` (`TOC-059`)** :
   - `EDGE_REQUIRE_ZONES=true` exige `len(zones) > 0` et ignore toute détection hors zone avant même d'armer le cooldown par caméra.
   - Classification automatique via `_classify_zone_event` : zone contenant `"caisse"` -> `drawer_open` (`high`), `"reserve"` ou `"stock"` -> `intrusion` (`high`), autre zone -> `suspicious_gesture` (`high` si `score >= 0.85`, sinon `medium`).
   - Topic MQTT configurable via `EDGE_MQTT_TOPIC` (défaut `frigate/events`, ex. orientable vers `frigate/reviews`).
   - Ajuster `EDGE_EVENT_COOLDOWN_SECONDS` (défaut `30s`) selon le trafic du magasin.

---

## 9. Interfaces utilisateurs : Backoffice Web (React) et Mobile (Flutter)

### 9.1 Backoffice Web (`backoffice/src/features/surveillance/`)

`SurveillancePage.tsx` orchestre 3 onglets selon les droits :
- **Centre d'alertes (`AlertsCenterTab.tsx`)** :
  - Cartes de synthèse (`SummaryChipsRow` : Total, En attente, Confirmées, Faux positifs), filtres par statut, type d'événement et caméra, tableau paginé avec badge de sévérité, résumé IA / état du clip (`formatClipStatusShort`).
  - Tiroir latéral `VideoEventDetailDrawer.tsx` : lecteur `ClipVideoPlayer.tsx` (récupération du `playback_url` via `useQuery(['clip-playback-token', id])`, contrôles HTML5 `preload="metadata"`, gestion explicite `<video onError>` avec message français et bouton `Réessayer`, bouton plein écran natif + fallback CSS fixe, bouton d'import d'un `.mp4` de test quand le clip n'est pas encore prêt), contexte opérationnel JSON, résultat IA (`ai_category`, `ai_confidence`, `ai_summary`) et actions de revue (`Faux positif` / `Confirmer` + notes).
  - Mapping complet et sans doublon des types POS/Edge dans `surveillanceLabels.ts` (`EVENT_TYPE_LABELS` + `LEGACY_EVENT_TYPE_LABELS` pour `sale_discount_high` / `decaissement`).
- **Caméras & Boîtiers** :
  - `EdgeNodesSection.tsx` : création de boîtier (`owner`/`store_admin` uniquement), modale d'affichage unique du token `tm_edge_...` avec bouton copier, rotation de token, suppression.
  - `CamerasTable.tsx` & `CameraFormModal.tsx` : déclaration des caméras (`name`, `location`, `magasin_id`, `edge_node_id`, `stream_key`, `is_active`).
- **Direct (`LiveCamerasTab.tsx` + `LiveStreamPlayer.tsx`)** :
  - Visible uniquement si `canManageNodes` ou permission `surveillance.live`.
  - Sélecteur de caméra multi-cartes avec badge `En ligne` / `Hors ligne`.
  - `LiveStreamPlayer` initie une session WebRTC WHEP (`RTCPeerConnection` `recvonly` -> `POST webrtc_url` `application/sdp`) puis bascule automatiquement sur `<video src={hls_url}>` si WebRTC échoue. Plein écran natif + fallback plein écran CSS.
- **Intégration croisée POS (`LinkedVideoDrawer.tsx` + `useLinkedVideoEvents.ts`)** :
  - Les écrans Ventes, Clôtures Z (Caisse) et Dépenses/Décaissements interrogent `POST /surveillance/events/lookup` par lots et affichent un bouton d'accès direct au clip vidéo corrélé à chaque opération.

### 9.2 Application Mobile Flutter (`mobile/lib/screens/surveillance/`)

- **Contrôle d'accès (`SurveillanceScreen.dart`)** :
  - Vérifie `user.canViewSurveillance` ; affiche un écran de restriction propre si refusé.
  - Adapte dynamiquement les onglets (`2` ou `3` onglets : `Alertes`, `Caméras`, et `Direct` uniquement si `user.canViewSurveillanceLive`).
  - Se recharge automatiquement lors d'un changement de boutique ou de magasin actif (`_loadedScopeKey`).
- **Onglet Alertes & Détail (`surveillance_alerts_tab.dart`, `video_event_detail_sheet.dart`, `clip_video_player_widget.dart`)** :
  - Lecture native des clips MP4 via `VideoPlayerController.networkUrl(token.playbackUri)`.
  - Gestion des 6 états `clip_status` dont `failed` (`"Échec de récupération du clip vidéo par le boîtier local."`) et traduction complète de tous les types POS/Edge (`high_discount`, `after_hours_sale`, `sale_cancelled`, `after_hours_cash_open`, `after_hours_expense`, `intrusion`) dans `VideoEventModel.eventTypeLabel`.
  - Revue confirmée / faux positif avec commentaire directement depuis le téléphone.
- **Plein écran immersif et rotation (`fullscreen_video_screen.dart`)** :
  - Ouverture directe en mode paysage immersif (`SystemUiMode.immersiveSticky`, `landscapeLeft`/`landscapeRight`) depuis un clip ou l'onglet `Direct` (`SurveillanceLiveTab`).
  - Bouton de bascule dynamique **Mode Portrait / Mode Paysage** et restauration propre de l'orientation système à la fermeture (`dispose`).

---

## 10. Guide complet de mise en place pas-à-pas

### 10.1 Scénario 1 — Développement et simulation locale (sans caméra physique)

Permet de valider toute la chaîne sur un poste développeur avec de vraies vidéos MP4 bouclées :

1. **Démarrer PostgreSQL + Backend + Backoffice** :
   - Vérifier les variables dans `backend/.env` (`DATABASE_URL`, `SECRET_KEY`, `CORS`, éventuellement `SURVEILLANCE_VLM_ENABLED=false` pour commencer).
   - Appliquer les migrations : `cd backend && alembic upgrade head`.
   - Lancer l'API sur `:8000` et le Backoffice Vite sur `:5173` (avec `VITE_API_URL=http://localhost:8000/api/v1`).
2. **Télécharger les vidéos de test libres de droits** (dépôt `intel-iot-devkit/sample-videos`, validation automatique `ftyp`) :

```bash
cd edge
cp .env.example .env
./scripts/download_sample_videos.sh
```

3. **Créer le boîtier et les caméras dans TocManager Backoffice** :
   - Ouvrir **Vidéosurveillance -> Caméras & Boîtiers**.
   - Cliquer **Ajouter un boîtier** (ex. `Mini-PC Simulation Local`) et copier le token `tm_edge_...`.
   - Ajouter deux caméras reliées à ce boîtier avec les clés exactes `akp_caisse_1` et `akp_rayon_1` (correspondant à `edge/.env.example`).
4. **Configurer `edge/.env` et démarrer la stack Edge** :

```bash
# Dans edge/.env :
# TOCMANAGER_API_URL=http://host.docker.internal:8000/api/v1
# EDGE_NODE_TOKEN=tm_edge_<votre_token>
docker compose -f docker-compose.edge.yml --env-file .env up -d
```

5. **Vérifier le fonctionnement** :
   - `docker compose -f docker-compose.edge.yml logs -f edge-agent` : doit afficher `200 OK` sur `/cameras`, `/heartbeat`, `/clip-requests`.
   - Interface Frigate locale : `http://localhost:5000`.
   - Direct HLS local : `http://localhost:8888/akp_caisse_1/index.m3u8` ; Direct WebRTC : `http://localhost:8889/akp_caisse_1/whep`.
   - Déclencher une remise >= 20% ou un remboursement en POS, puis constater l'apparition de l'alerte et la lecture du clip dans le Backoffice.

### 10.2 Scénario 2 — Déploiement sur boutique physique (caméras IP réelles)

#### A. Prérequis matériels et réseau sur site
- **Boîtier Edge recommandé** : Mini-PC Linux (`x86_64` type Intel N100/i3, 8 à 16 Go RAM, SSD 256 Go+, Ubuntu Server LTS + Docker Engine + Docker Compose v2).
- **Accélération IA (optionnelle mais recommandée au-delà de 2 caméras)** : Google Coral USB/M.2 EdgeTPU ou iGPU Intel OpenVINO à la place du détecteur CPU (`cpu1`).
- **Caméras IP** : compatibles RTSP / H.264 (Hikvision, Dahua, Reolink, Axis, Tapo RTSP). Configurer idéalement **deux flux** par caméra :
  - **Sub-stream** (ex. `768x432` ou `640x480` à 5 fps, H.264 Baseline sans B-frames) dédié à la détection `Frigate` et au direct faible latence.
  - **Main-stream** (ex. `1080p` ou `4MP`, H.264) dédié à l'enregistrement `record` / extraction des clips preuves.
- **Cloisonnement LAN** : placer les caméras dans un VLAN sans accès Internet sortant direct ; seul le mini-PC y accède en RTSP sur le LAN et sort en HTTPS vers l'API TocManager.

#### B. Adaptation de MediaMTX et Frigate aux flux caméras réels
1. Dans `edge/mediamtx.yml` (ou via variables d'environnement MediaMTX), déclarer un chemin par `stream_key` créé dans TocManager afin que MediaMTX tire lui-même le RTSP de la caméra IP (une seule connexion sur la caméra) :

```yaml
paths:
  akp_caisse_1:
    source: rtsp://cam_user:cam_pass@192.168.10.51:554/Streaming/Channels/101
    sourceProtocol: tcp
    sourceOnDemand: no
  akp_rayon_1:
    source: rtsp://cam_user:cam_pass@192.168.10.52:554/Streaming/Channels/101
    sourceProtocol: tcp
    sourceOnDemand: no
```

2. Dans `edge/frigate/config.yml`, faire pointer Frigate sur `rtsp://mediamtx:8554/<stream_key>`, activer `record.enabled: true` (`retain: days: 2 mode: motion`), définir les `zones` et `required_zones`, et lancer uniquement `mosquitto`, `mediamtx`, `frigate` et `edge-agent` (sans les services `ffmpeg-cam-*`).
3. Enrôler le boîtier et les caméras dans le Backoffice Cloud TocManager avec les `stream_key` identiques (`akp_caisse_1`, etc.) et reporter `EDGE_NODE_TOKEN` dans le `.env` du mini-PC.

### 10.3 Scénario 3 — Déploiement Cloud Production & Coolify

#### Étape 1 — Backend Cloud (`api.tocmanager.locarapide.com`)
1. Configurer les variables d'environnement de sécurité et stockage persistant :
   - `ENVIRONMENT=production`, `SECRET_KEY` (>= 32 caractères), `DATABASE_URL` PostgreSQL.
   - **Obligatoire pour la pérennité des clips** : configurer Cloudflare R2 / S3 (`S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_REGION=auto`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`), **ou à défaut** monter un volume Docker persistant sur `/app/uploads`.
   - Option VLM : `SURVEILLANCE_VLM_ENABLED=true`, `SURVEILLANCE_VLM_PROVIDER=gemini`, `SURVEILLANCE_VLM_MODEL=gemini-2.0-flash`, `SURVEILLANCE_VLM_API_KEY=<clé>`.
   - Option Direct Live : `SURVEILLANCE_LIVE_WEBRTC_BASE_URL=https://<domaine-webrtc>`, `SURVEILLANCE_LIVE_HLS_BASE_URL=https://<domaine-hls>`, `SURVEILLANCE_MEDIAMTX_WEBHOOK_SECRET=<secret_aleatoire>`.
2. Vérifier la migration et le statut de santé :
   - Au démarrage, `backend/Dockerfile` exécute `alembic upgrade head && python run.py`.
   - Tester `GET https://api.tocmanager.locarapide.com/health/ready` -> `database: "ok"`, `storage: "r2"` (ou `"local"` si volume persistant).

#### Étape 2 — Backoffice Web (`app.tocmanager.locarapide.com`)
1. Builder avec `VITE_API_URL=https://api.tocmanager.locarapide.com/api/v1`.
2. Vérifier après déploiement que l'en-tête HTTP `Content-Security-Policy` inclut bien `media-src 'self' https: blob:;` :
   `curl -sSI https://app.tocmanager.locarapide.com/ | grep -i content-security-policy`

#### Étape 3 — Stack Edge / Simulation sur Coolify (`tocmanager-edge`)
Architecture de déploiement multi-ports validée sur Coolify :
1. **Service Docker Compose (`tocmanager-edge-media`)** :
   - `mosquitto` : sans port hôte exposé (évite tout conflit sur `:1883` avec d'autres stacks du serveur), joignable via hostname `mosquitto:1883` sur le réseau interne Compose.
   - `mediamtx` : `SERVICE_URL_MEDIAMTX_8889` exposé par Traefik/Caddy en HTTPS pour WebRTC WHEP ; ports `"8189:8189/udp"` et `"8189:8189/tcp"` publiés directement sur l'hôte ; `MTX_WEBRTCADDITIONALHOSTS=<IP_PUBLIQUE_SERVEUR>` pour la négociation ICE derrière NAT ; `MTX_RTSP=yes`, `MTX_HLS=yes`, `MTX_HLSVARIANT=lowLatency`, `MTX_WEBRTCALLOWORIGIN=*`, `MTX_HLSALLOWORIGIN=*`.
   - `hls-proxy` (`nginx:alpine`) : proxy léger avec `SERVICE_URL_HLS_PROXY_80` transmettant vers `http://mediamtx:8888` avec `proxy_buffering off` pour contourner la limite d'un port HTTP principal par conteneur dans Coolify.
   - `ffmpeg-cam-*` : transcodent une seule fois la vidéo source dans le volume persistant `sample_videos` en H.264 Baseline sans audio (`-an -c:v libx264 -profile:v baseline -level 3.1 -pix_fmt yuv420p -bf 0 -g 25 -movflags +faststart`) puis bouclent avec `-c copy -an`.
   - `frigate` : `SERVICE_URL_FRIGATE_5000` (UI HTTPS), `mem_limit: 768m`, `shm_size: 128mb`, détecteur CPU `num_threads: 1`. (Peut être arrêté sans impacter le direct MediaMTX ni l'agent pour les clips POS.)
2. **Application Agent (`tocmanager-edge-agent`)** :
   - Déployée depuis `Cyrleo/tocmanager:main` avec Dockerfile `edge/agent/Dockerfile`.
   - Connectée au réseau Docker du service `tocmanager-edge-media` pour résoudre `mosquitto`, `mediamtx` et `frigate` par nom DNS interne.
   - Variables : `TOCMANAGER_API_URL`, `EDGE_NODE_TOKEN`, `MEDIAMTX_RTSP_BASE=rtsp://mediamtx:8554`, `FRIGATE_URL=http://frigate:5000`, `MQTT_HOST=mosquitto`, `MQTT_PORT=1883`.
3. **Sécurisation Webhook MediaMTX (recommandé en production)** :
   - Configurer dans MediaMTX :
     `MTX_AUTHMETHOD=http`
     `MTX_AUTHHTTPADDRESS=https://api.tocmanager.locarapide.com/api/v1/surveillance/live/mediamtx-auth`
   - Pour publier un flux vers MediaMTX sécurisé, transmettre `?edge_token=tm_edge_...` dans l'URL RTSP de publication.

---

## 11. Référence complète des variables d'environnement et paramètres

### 11.1 Backend (`backend/app/core/config.py`)

| Variable | Défaut | Rôle / Contrainte |
| :--- | :--- | :--- |
| `ENVIRONMENT` | `development` | En `production`, impose `SECRET_KEY >= 32` chars et interdit `*` dans CORS. |
| `DATABASE_URL` | `sqlite:///./tocmanager.db` | DSN PostgreSQL (`postgresql://...`) en prod avec support RLS. |
| `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_REGION`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | `None` / `auto` | Active le stockage objet Cloudflare R2 / S3 pour images et clips vidéo. |
| `LOCAL_UPLOAD_DIR` | `./uploads` | Répertoire fallback si R2 non configuré (monter un volume persistant). |
| `SURVEILLANCE_CLIP_MAX_MB` | `50` | Taille maximale acceptée pour un clip MP4. |
| `SURVEILLANCE_CLIP_TOKEN_TTL_SECONDS` | `300` | Durée de validité (min `30s`) du JWT `clip_playback`. |
| `SURVEILLANCE_CLIP_RETENTION_DAYS` | `30` | Durée de rétention en jours avant expiration et suppression physique via `clip_retention_service.py`. |
| `SURVEILLANCE_VLM_ENABLED` | `false` | Active l'analyse IA asynchrone des clips à l'upload. |
| `SURVEILLANCE_VLM_PROVIDER` | `gemini` | Provider actif : `gemini`, `mock` ou `claude` (placeholder). |
| `SURVEILLANCE_VLM_MODEL` | `gemini-2.0-flash` | Modèle VLM appelé. |
| `SURVEILLANCE_VLM_API_KEY` | `None` | Clé secrète API du provider VLM. |
| `SURVEILLANCE_VLM_MAX_MB` | `20` | Taille max du clip transmis au VLM. |
| `SURVEILLANCE_VLM_TIMEOUT_S` | `45` | Timeout HTTP (min `5s`) vers le provider VLM. |
| `SURVEILLANCE_LIVE_WEBRTC_BASE_URL` | `None` | Base URL publique WHEP (ex. `https://toc-edge-webrtc.devcops.me`). |
| `SURVEILLANCE_LIVE_HLS_BASE_URL` | `None` | Base URL publique HLS (ex. `https://toc-edge-hls.devcops.me`). |
| `SURVEILLANCE_LIVE_TOKEN_TTL_SECONDS` | `300` | TTL (min `30s`) du JWT `surveillance_live`. |
| `SURVEILLANCE_MEDIAMTX_WEBHOOK_SECRET` | `None` | Secret vérifié via `X-Webhook-Secret` sur `/live/mediamtx-auth`. |

### 11.2 Agent Edge (`edge/agent/config.py`)

| Variable | Défaut | Rôle |
| :--- | :--- | :--- |
| `TOCMANAGER_API_URL` | `http://host.docker.internal:8000/api/v1` | URL de base de l'API TocManager. |
| `EDGE_NODE_TOKEN` | _(requis)_ | Token secret `tm_edge_<boutique>_...` du boîtier. |
| `FRIGATE_URL` | `http://frigate:5000` | URL HTTP interne NVR Frigate pour récupération prioritaire de clips. |
| `MEDIAMTX_RTSP_BASE` | `rtsp://mediamtx:8554` | URL RTSP de secours pour capture FFmpeg directe. |
| `SAMPLE_VIDEOS_DIR` | `/sample_videos` | Dossier MP4 fallback pour tests hors ligne. |
| `MQTT_HOST` / `MQTT_PORT` | `mosquitto` / `1883` | Broker MQTT écoutant le topic `frigate/events`. |
| `EDGE_POLL_INTERVAL_SECONDS` | `5` | Fréquence d'interrogation de `GET /edge/clip-requests`. |
| `EDGE_HEARTBEAT_INTERVAL_SECONDS` | `30` | Fréquence d'envoi de `POST /edge/heartbeat` et mise à jour des caméras. |
| `EDGE_MIN_DETECTION_SCORE` | `0.6` | Score minimum Frigate pour transmettre un événement MQTT. |
| `EDGE_ALLOWED_LABELS` | `person` | Liste CSV des labels Frigate relayés vers TocManager. |
| `EDGE_CLIP_MAX_RETRIES` | `3` | Nombre maximal d'échecs d'extraction/upload avant appel à `/fail`. |
| `EDGE_EVENT_COOLDOWN_SECONDS` | `30` | Cooldown MQTT en secondes par `stream_key` pour éviter les rafales. |
| `EDGE_REQUIRE_ZONES` | `false` (`true` en prod) | Ignore les détections sans zone (`frigate_zones: []`) avant le cooldown par caméra. |
| `EDGE_MQTT_TOPIC` | `frigate/events` | Topic MQTT souscrit par `FrigateMqttListener`. |
| `EDGE_FIRMWARE_VERSION` | `toc-edge-1.0.0` | Version logicielle signalée au backend à chaque heartbeat. |

### 11.3 Paramètres métier par boutique (`StoreSetting`)

| Clé `StoreSetting.key` | Défaut | Effet |
| :--- | :--- | :--- |
| `surveillance_discount_threshold_pct` | `20.0` | Pourcentage de remise déclenchant `high_discount`. |
| `surveillance_opening_hour` | `None` | Heure UTC d'ouverture `HH:MM` pour détection hors horaires. |
| `surveillance_closing_hour` | `None` | Heure UTC de fermeture `HH:MM` pour détection hors horaires. |
| `surveillance_clip_padding_seconds` | `15` | Marge avant/après en secondes (bornée `[5..120]`) pour les clips POS. |

---

## 12. Exploitation, monitoring, sauvegardes et dimensionnement

- **Sondes de santé Backend** :
  - `GET /health/live` : vivacité processus FastAPI.
  - `GET /health/ready` : vérifie PostgreSQL (`SELECT 1`) et retourne `"storage": "r2"` ou `"local"` (`503` si dégradé).
- **Observabilité structurée (`backend/app/core/logging.py`)** :
  - Logs JSON mono-ligne (`request_id`, `user_id`, `boutique_id`, `method`, `path`, `status_code`, `duration_ms`), propagation d'en-tête `X-Request-Id` et intégration optionnelle **Sentry** (`SENTRY_DSN`, `send_default_pii=False`).
- **Supervision Edge** :
  - `EdgeNode.last_heartbeat_at` est rafraîchi toutes les `30s` (et lors des appels authentifiés). Surveiller côté logs `tocmanager-edge-agent` les réponses `HTTP/1.1 200 OK` / `201 Created` et d'éventuels warnings `Clip extraction/upload failed`.
- **Dimensionnement et maîtrise CPU/RAM** :
  - Sur serveur partagé / petit VPS ou mini-PC, plafonner le conteneur Frigate (`mem_limit: 768m` à `1536m`), utiliser des flux détection bas débit (`<= 5 fps`, `768x432` ou `640x480`) et activer le détecteur matériel dès que plus de 2 caméras sont actives.
  - Couper `frigate` si seuls les clips déclenchés par la caisse POS sont nécessaires (`ClipExtractor` capture alors directement via `MediaMTX RTSP`).
- **Rétention et sauvegardes** :
  - Les métadonnées (`edge_nodes`, `cameras`, `video_events`, `clip_requests`) sont incluses dans les sauvegardes PostgreSQL standard (cf. `docs/RUNBOOK_BACKUP_RESTORE.md`).
  - Purge automatisée des clips vidéo (`TOC-060`) : `backend/app/services/clip_retention_service.py` supprime physiquement les objets R2/S3 ou locaux via `delete_video_clip()` au-delà de `SURVEILLANCE_CLIP_RETENTION_DAYS` (défaut `30j`) et passe `clip_status` à `"expired"` (support `dry_run`, préservation `ready` si le stockage est indisponible). Déclenchable via `POST /api/v1/surveillance/events/purge-expired` (`owner`/`store_admin`) ou en tâche cron quotidienne `PYTHONPATH=. python backend/scripts/purge_expired_clips.py --days 30` (Coolify Scheduled Task). Sur R2/S3, compléter par une règle Lifecycle S3 sur `boutiques/*/clips/` et une rétention Frigate locale courte (`record.retain.days: 2`).

---

## 13. Guide de dépannage (Troubleshooting)

| Symptôme observé | Cause racine probable | Vérification rapide | Résolution |
| :--- | :--- | :--- | :--- |
| **`No video with supported format...` (Firefox) alors que `clip_status=ready`** | 1) CSP Nginx sans `media-src` bloquant le domaine `api.*` cross-origin ; **ou** 2) `404` sur `/clip?token=...` après redéploiement avec `storage: local` éphémère. | Inspecter `curl -sSI app.*/` (directive `media-src`) et onglet Réseau F12 sur `.../clip?token=...` (`206` vs `404`). | S'assurer que `backoffice/nginx.conf` contient `media-src 'self' https: blob:;` (`TOC-057`) ; configurer R2/S3 ou un volume persistant `/app/uploads` sur le backend prod. |
| **`Relais Direct MediaMTX non configuré sur le serveur`** | Variables `SURVEILLANCE_LIVE_WEBRTC_BASE_URL` / `HLS` vides dans le backend. | Tester `POST /cameras/{id}/live-token` et observer `live_configured`. | Renseigner les URLs publiques MediaMTX WebRTC/HLS dans l'env backend. |
| **WebRTC WHEP échoue ou flux figé / vert** | 1) Port ICE `8189/udp+tcp` bloqué ; 2) `MTX_WEBRTCADDITIONALHOSTS` manquant ; 3) Flux source avec B-frames ou audio incompatible. | Logs `mediamtx` (`[WebRTC] peer connection established`) + inspection SDP/ICE. | Ouvrir `8189/udp+tcp`, définir l'IP publique dans `MTX_WEBRTCADDITIONALHOSTS`, réencoder en H.264 Baseline `-bf 0 -pix_fmt yuv420p -an`. |
| **Aucune alerte générée par Frigate** | 1) Flux détection trop lourd / CPU saturé ; 2) `record.enabled: false` (clip impossible) ; 3) Zone ou filtre trop restrictif. | Ouvrir UI Frigate (`:5000`), vérifier logs `frigate` et `mosquitto` / `edge-agent`. | Abaisser `detect.fps` (2 à 5 fps), activer `required_zones` adaptés, vérifier `MQTT_HOST` et `EDGE_MIN_DETECTION_SCORE`. |
| **Clips coincés à `Clip en attente` indéfiniment** | `record.enabled: false` dans Frigate ET flux RTSP `mediamtx` injoignable, ou `edge-agent` arrêté / mauvais `EDGE_NODE_TOKEN`. | Consulter logs `edge-agent` (`401 Unauthorized` ou warnings `Clip extraction failed`). | Vérifier `EDGE_NODE_TOKEN`, joignabilité `rtsp://mediamtx:8554/<stream_key>` et mise à jour `TOC-057` (`failed` propagé après 3 essais). |
| **Rafale de dizaines d'alertes pour une seule personne** | `frigate/events` envoie `new` + `update` + `end` en boucle rapide sans temporisation. | Vérifier timestamps rapprochés dans le Centre d'alertes. | Activer/augmenter `EDGE_EVENT_COOLDOWN_SECONDS=30` et configurer `required_zones` + `inertia` dans Frigate. |
| **Conteneur `mosquitto` refuse de démarrer en Coolify** | Port `1883` déjà utilisé sur l'hôte par un autre service. | `docker ps` / erreur `bind: address already in use`. | Ne pas exposer `:1883` sur l'hôte dans `docker-compose` Cloud ; communiquer sur le réseau interne Compose (`mosquitto:1883`). |
| **`403 Accès au direct vidéo réservé...` pour un manager** | Permission optionnelle `surveillance.live` non attribuée à cet utilisateur. | Inspecter `user.permissions` dans la gestion utilisateurs. | Activer l'accès au direct vidéo sur le compte manager concerné (ou utiliser un rôle `owner`/`store_admin`). |

---

## 14. Tests, validation qualité et feuille de route

### 14.1 Suites de tests automatisés existantes

Chaque brique du module surveillance dispose d'une couverture dédiée :

- **Agent Edge (`pytest`)** : `cd edge && pytest` (`edge/tests/test_edge_agent.py`, `edge/tests/test_edge_sim_config.py` — traduction MQTT, cooldown par caméra, retries avant `/fail`, cascade d'extraction, heartbeat, validité Compose/MediaMTX/Frigate).
- **Backend FastAPI (`pytest`)** : `cd backend && PYTHONPATH=. pytest tests/test_toc047_surveillance_core.py tests/test_toc048_video_correlation.py tests/test_toc051_vlm_worker.py tests/test_toc052_surveillance_clips.py tests/test_toc055_edge_agent_api.py tests/test_toc056_live_webrtc_rbac.py tests/test_toc060_clip_retention.py` (RLS multi-tenant, RBAC, corrélation POS, tokens, Range HTTP `206`, validation MP4, VLM Mock/Gemini, webhook MediaMTX, échec clip, rétention et purge `dry_run`/idempotente).
- **Backoffice Web (`Vitest` + `ESLint` + `tsc/Vite`)** : `cd backoffice && npx vitest run --no-file-parallelism && npm run lint && npm run build` (`SurveillanceAlerts.test.tsx`, `SurveillanceCameras.test.tsx`, `SurveillanceLiveAndRbac.test.tsx`, `nginxConfig.test.ts`).
- **Mobile Flutter (`flutter analyze` + `flutter test`)** : `cd mobile && flutter analyze --no-pub && flutter test --no-pub test/toc050_surveillance_test.dart test/toc056_live_stream_test.dart`.

### 14.2 Pistes d'évolution restantes (déploiement terrain & prod)

1. **Stockage Cloud pérenne en production (`api.*`)** : activer Cloudflare R2 (`S3_*`) ou monter un volume persistant `/app/uploads` sur `api.tocmanager.locarapide.com` pour supprimer tout risque de `404` après redéploiement.
2. **Activation VLM Gemini en production (`api.*`)** : renseigner `SURVEILLANCE_VLM_ENABLED=true` et `SURVEILLANCE_VLM_API_KEY` pour qualifier automatiquement chaque clip reçu.
3. **Planification cron de purge rétention** : configurer une tâche planifiée quotidienne exécutant `python backend/scripts/purge_expired_clips.py --days 30` (Coolify Scheduled Task).
4. **Déploiement matériel en boutique physique** : mini-PC dédié avec Coral TPU / OpenVINO + caméras IP H.264 Baseline câblées sur VLAN privé, remplaçant les conteneurs de simulation FFmpeg.
5. **Authentification webhook MediaMTX active par défaut** : activer `authMethod: http` + `SURVEILLANCE_MEDIAMTX_WEBHOOK_SECRET` sur toutes les instances MediaMTX exposées publiquement.

---

## 15. Évolution Enregistrement Continu & IA Locale CPU (`TOC-062` à `TOC-065`)

- **`TOC-062` — Enregistrement continu et indexation par timestamp** : l'Agent Edge (`EDGE_RECORDING_MODE=continuous`) pousse au fur et à mesure les segments MP4 principaux via `POST /api/v1/surveillance/edge/recordings/upload`. Chaque alerte (`VideoEvent`) stocke `recording_id`, `alert_timestamp` et `alert_offset_seconds` pour que les lecteurs Web et Mobile positionnent directement la lecture au bon repère temporel.
- **`TOC-064` — Détection d'uniforme sans ré-entraînement** : modèle unique d'embeddings CPU (`PillowTorsoUniformEmbedder` ou `OnnxUniformEmbedder`) comparant les personnes aux photos multi-angles uploadées dans le Backoffice (`SURVEILLANCE_UNIFORM_*`), strictement isolées par `boutique_id`.
- **`TOC-065` — Reconnaissance faciale locale optionnelle (RGPD)** : activable par boutique (désactivée par défaut), stockage exclusif des embeddings vectoriels (`EmployeeFaceReference`), identification multi-visages et purge immédiate à la suppression d'un employé.
- **`TOC-063` — Pipeline unifié pré-VLM + VLM local CPU** : `alert_analysis_pipeline.py` extrait 1 à 3 frames redimensionnées autour du timestamp (`video_frame_extractor.py`), exécute TOC-064 et TOC-065 avant le VLM (économie CPU si l'alerte est filtrée par une règle de zone), puis enrichit le prompt du VLM local (`local_ollama` / `local_openai`, sérialisé via `SURVEILLANCE_VLM_CONCURRENCY=1`).

### 15.1 Déploiement Stack IA Locale CPU (`TOC-066`)

Pour activer en production CPU (Docker Compose / Coolify) la détection multi-visages (`InsightFace` `buffalo_s`), la reconnaissance d'uniformes (`ONNX` / repli HSV) et l'analyse VLM locale (`Ollama` `qwen2.5vl:3b`), utiliser le fichier [`docker-compose.surveillance-ai.yml`](../docker-compose.surveillance-ai.yml) en complément de [`docker-compose.yml`](../docker-compose.yml) :

1. **Conteneurs embarqués (`docker-compose.surveillance-ai.yml`)** :
   - `ollama` (`ollama/ollama:latest`, volume `tocmanager_ollama_models`, `OLLAMA_NUM_PARALLEL=1`, limites CPU/RAM configurables).
   - `ollama-init` : télécharge automatiquement `${OLLAMA_VLM_MODEL:-qwen2.5vl:3b}` une fois `ollama` sain.
   - `surveillance-ai` (`./services/surveillance_ai/Dockerfile`, volume `tocmanager_surveillance_ai_models`, FastAPI `:8090` avec `GET /health`, `POST /faces/embed`, `POST /uniforms/embed`).
   - `ffmpeg` est installé dans `backend/Dockerfile` pour l'extraction de frames vidéo côté serveur.
   - **Isolation réseau** : aucun port hôte (`ports:`) n'est exposé par `ollama` ni `surveillance-ai` ; la communication s'effectue uniquement sur le réseau Docker interne.
2. **Variables d'environnement backend** :
   - `SURVEILLANCE_VLM_ENABLED=true`, `SURVEILLANCE_VLM_PROVIDER=local_ollama`, `SURVEILLANCE_VLM_BASE_URL=http://ollama:11434`, `SURVEILLANCE_VLM_MODEL=qwen2.5vl:3b`
   - `SURVEILLANCE_FACE_PROVIDER=http`, `SURVEILLANCE_FACE_HTTP_URL=http://surveillance-ai:8090`
   - `SURVEILLANCE_UNIFORM_MODEL_PROVIDER=http`, `SURVEILLANCE_UNIFORM_HTTP_URL=http://surveillance-ai:8090`
3. **Démarrage combiné Docker Compose / Coolify** :
   - En overlay Compose : `docker compose -f docker-compose.yml -f docker-compose.surveillance-ai.yml up -d --build`
   - Sur Coolify : déployer `docker-compose.surveillance-ai.yml` dans le même réseau Docker interne que `backend` (ou monter un modèle `.onnx` d'uniforme dans `/models/uniforms/` via `UNIFORM_ONNX_MODEL_PATH`).


