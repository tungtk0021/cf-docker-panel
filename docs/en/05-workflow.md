# Workflow

## Architecture

```mermaid
flowchart LR
  U[Visitor] -->|HTTPS| CF[Cloudflare]
  CF -->|outbound tunnel| T[cloudflared]
  subgraph S[Server - cfp_edge network]
    T --> A[Services]
    T --> N[Nginx Proxy Manager]
    P[Panel] -->|Docker socket| A
  end
  T -.-> L[Other LAN machines]
  P -->|API token| CF
  Q[Admin] -->|HTTPS 8443| P
```

## First installation

```mermaid
flowchart TD
  A[sudo ./install.sh] --> B{OS and clock OK?}
  B -- No --> X[Stop and explain]
  B -- Yes --> C[Install Docker if missing<br>start the panel]
  C --> D[Web or terminal:<br>account, token, domain, services]
  D --> E{DNS name already used?}
  E -- Yes, no overwrite --> D
  E -- No --> F[Create tunnel]
  F --> G[Start each service<br>create its account]
  G --> H[Apply Access if chosen]
  H --> I[Create routes and DNS]
  I --> J[Done]
```

Access is applied **before** a name goes public and removed only **after** the name is gone.

## Running install.sh again

```mermaid
flowchart TD
  A[sudo ./install.sh] --> B[Rebuild the panel]
  B --> C{Setup finished?}
  C -- No --> D[Print setup code]
  C -- Yes --> E[Back up] --> F[Pull pinned versions<br>restart services] --> G[Sync Cloudflare]
```
