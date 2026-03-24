# Deployment

This guide covers deploying Know Your Stuff to Kubernetes — from a basic cluster deployment to production-hardened setups on AWS EKS and GCP GKE.

## Overview

The deployment model is the same everywhere:

1. Build and push Docker images for the Go API and Python agent
2. Apply Kubernetes manifests (namespace, configmap, secret, deployment, service, HPA)
3. Optionally configure an Ingress for external access
4. Configure sync (polling, webhook, or Kafka) to keep the knowledge base updated

All manifests are in `deploy/k8s/`.

## Building Docker Images

```bash
# Build both images
docker build -t your-registry/kys-api:latest ./api
docker build -t your-registry/kys-agent:latest ./agent

# Push to your registry
docker push your-registry/kys-api:latest
docker push your-registry/kys-agent:latest
```

Replace `your-registry` with your container registry:
- **Docker Hub**: `docker.io/youruser`
- **GitHub Container Registry**: `ghcr.io/your-org`
- **AWS ECR**: `123456789.dkr.ecr.us-east-1.amazonaws.com`
- **GCP Artifact Registry**: `us-docker.pkg.dev/your-project/your-repo`

## Basic Kubernetes Deployment

Works on any Kubernetes cluster (minikube, kind, EKS, GKE, AKS, etc.).

### 1. Update image references

Edit `deploy/k8s/deployment.yml` and replace the image placeholders:

```yaml
# Change these:
image: ghcr.io/your-org/know-your-stuff-api:latest
image: ghcr.io/your-org/know-your-stuff-agent:latest
```

### 2. Configure secrets

Edit `deploy/k8s/secret.yml` and replace all `REPLACE_ME` values:

```yaml
stringData:
  KYS_API_KEYS: "your-prod-api-key-1,your-prod-api-key-2"
  KYS_KNOWLEDGE_REPO_URL: "https://github.com/your-org/your-docs.git"
  KYS_KNOWLEDGE_GIT_TOKEN: "ghp_your_token"
  KYS_AGENT_LLM_API_KEY: "sk-your-key"
  KYS_AGENT_LLM_BASE_URL: "https://api.openai.com/v1"
```

For production, use an external secrets manager instead of plain Secret manifests. See [Production Hardening](#production-hardening).

### 3. Review the ConfigMap

Edit `deploy/k8s/configmap.yml` if you need to change defaults (model names, sync interval, rate limits, etc.).

### 4. Apply manifests

```bash
# Apply in order (namespace first, then config, then workloads)
kubectl apply -f deploy/k8s/namespace.yml
kubectl apply -f deploy/k8s/configmap.yml
kubectl apply -f deploy/k8s/secret.yml
kubectl apply -f deploy/k8s/deployment.yml
kubectl apply -f deploy/k8s/service.yml
kubectl apply -f deploy/k8s/hpa.yml
kubectl apply -f deploy/k8s/pdb.yml

# Optionally, apply ingress if you want external access
kubectl apply -f deploy/k8s/ingress.yml
```

Or apply everything at once:

```bash
kubectl apply -f deploy/k8s/
```

### 5. Verify

```bash
# Watch pods come up
kubectl -n kys get pods -w

# You should see:
# NAME                               READY   STATUS    RESTARTS   AGE
# know-your-stuff-xxxxx-yyyyy        3/3     Running   0          45s
# know-your-stuff-xxxxx-zzzzz        3/3     Running   0          45s

# Check init container logs (knowledge repo clone)
kubectl -n kys logs <pod-name> -c init-knowledge

# Check API logs
kubectl -n kys logs <pod-name> -c api

# Check agent logs
kubectl -n kys logs <pod-name> -c agent

# Port-forward to test locally
kubectl -n kys port-forward svc/know-your-stuff 8080:80

# Test
curl -s -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer your-prod-api-key-1" \
  -d '{"question": "What is this project about?"}' | python3 -m json.tool
```

## AWS EKS Deployment

### Prerequisites

- An EKS cluster
- `kubectl` configured to talk to it (`aws eks update-kubeconfig --name your-cluster`)
- ECR repository for images
- (Optional) AWS Load Balancer Controller for ALB Ingress
- (Optional) External Secrets Operator for AWS Secrets Manager integration

### Image Registry (ECR)

```bash
# Create ECR repos
aws ecr create-repository --repository-name kys-api
aws ecr create-repository --repository-name kys-agent

# Login
aws ecr get-login-password | docker login --username AWS --password-stdin 123456789.dkr.ecr.us-east-1.amazonaws.com

# Build, tag, push
docker build -t 123456789.dkr.ecr.us-east-1.amazonaws.com/kys-api:latest ./api
docker build -t 123456789.dkr.ecr.us-east-1.amazonaws.com/kys-agent:latest ./agent
docker push 123456789.dkr.ecr.us-east-1.amazonaws.com/kys-api:latest
docker push 123456789.dkr.ecr.us-east-1.amazonaws.com/kys-agent:latest
```

Update `deploy/k8s/deployment.yml` with the ECR image URIs.

### ALB Ingress

If using the AWS Load Balancer Controller, modify `deploy/k8s/ingress.yml`:

```yaml
metadata:
  annotations:
    kubernetes.io/ingress.class: alb
    alb.ingress.kubernetes.io/scheme: internet-facing        # or "internal"
    alb.ingress.kubernetes.io/target-type: ip
    alb.ingress.kubernetes.io/listen-ports: '[{"HTTPS":443}]'
    alb.ingress.kubernetes.io/certificate-arn: arn:aws:acm:us-east-1:123456789:certificate/xxxx
    alb.ingress.kubernetes.io/healthcheck-path: /healthz
spec:
  ingressClassName: alb
```

### Secrets via AWS Secrets Manager

Instead of plain K8s Secrets, use [External Secrets Operator](https://external-secrets.io/):

```yaml
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: kys-secrets
  namespace: kys
spec:
  refreshInterval: 1h
  secretStoreRef:
    name: aws-secrets-manager
    kind: ClusterSecretStore
  target:
    name: kys-secrets
  data:
    - secretKey: KYS_API_KEYS
      remoteRef:
        key: kys/prod
        property: api_keys
    - secretKey: KYS_AGENT_LLM_API_KEY
      remoteRef:
        key: kys/prod
        property: llm_api_key
    - secretKey: KYS_KNOWLEDGE_GIT_TOKEN
      remoteRef:
        key: kys/prod
        property: git_token
    - secretKey: KYS_KNOWLEDGE_REPO_URL
      remoteRef:
        key: kys/prod
        property: knowledge_repo_url
```

### Node Sizing

Each pod requests ~350m CPU and ~448Mi memory (total across all containers). Recommended:
- **Development**: `t3.medium` (2 vCPU, 4 GiB) — fits 5-8 pods per node
- **Production**: `m5.large` (2 vCPU, 8 GiB) — fits 4-5 pods per node with headroom

## GCP GKE Deployment

### Prerequisites

- A GKE cluster
- `gcloud` and `kubectl` configured
- Artifact Registry for images
- (Optional) GKE Ingress (GCLB) for external access
- (Optional) Config Connector or External Secrets for Secret Manager integration

### Image Registry (Artifact Registry)

```bash
# Create a Docker repo
gcloud artifacts repositories create kys \
  --repository-format=docker \
  --location=us-central1

# Authenticate Docker
gcloud auth configure-docker us-central1-docker.pkg.dev

# Build, tag, push
docker build -t us-central1-docker.pkg.dev/your-project/kys/api:latest ./api
docker build -t us-central1-docker.pkg.dev/your-project/kys/agent:latest ./agent
docker push us-central1-docker.pkg.dev/your-project/kys/api:latest
docker push us-central1-docker.pkg.dev/your-project/kys/agent:latest
```

### GKE Ingress (GCLB)

Modify `deploy/k8s/ingress.yml` for GKE:

```yaml
metadata:
  annotations:
    kubernetes.io/ingress.class: gce
    # For a static IP:
    kubernetes.io/ingress.global-static-ip-name: kys-ip
    # For managed TLS:
    networking.gke.io/managed-certificates: kys-cert
spec:
  ingressClassName: gce
```

For managed TLS, create a `ManagedCertificate`:

```yaml
apiVersion: networking.gke.io/v1
kind: ManagedCertificate
metadata:
  name: kys-cert
  namespace: kys
spec:
  domains:
    - kys.your-domain.com
```

### Secrets via GCP Secret Manager

Using External Secrets Operator with GCP:

```yaml
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: kys-secrets
  namespace: kys
spec:
  refreshInterval: 1h
  secretStoreRef:
    name: gcp-secret-manager
    kind: ClusterSecretStore
  target:
    name: kys-secrets
  data:
    - secretKey: KYS_API_KEYS
      remoteRef:
        key: kys-api-keys
    - secretKey: KYS_AGENT_LLM_API_KEY
      remoteRef:
        key: kys-llm-api-key
    - secretKey: KYS_KNOWLEDGE_GIT_TOKEN
      remoteRef:
        key: kys-git-token
    - secretKey: KYS_KNOWLEDGE_REPO_URL
      remoteRef:
        key: kys-knowledge-repo-url
```

### Kafka Sync on GCP

If your organization uses a Kafka-based event bus for repo update notifications:

1. Update the ConfigMap:
   ```yaml
   KYS_SYNC_MODE: "kafka"
   ```

2. Add Kafka connection details to the Secret:
   ```yaml
   KYS_KAFKA_BROKERS: "kafka-broker-1.internal:9092,kafka-broker-2.internal:9092"
   KYS_KAFKA_TOPIC: "your-docs-updated-topic"
   KYS_KAFKA_GROUP_ID: "kys-prod"
   ```

3. Ensure the GKE cluster has network access to the Kafka brokers (VPC peering, firewall rules, etc.).

## Sync Strategies in Production

### Polling (simplest)

The default. The sync sidecar runs `git pull` on an interval. Good enough for most cases where a few minutes of staleness is acceptable.

```yaml
# In configmap.yml
KYS_SYNC_MODE: "poll"
KYS_SYNC_POLL_INTERVAL: "5m"    # Adjust as needed
```

### Webhook (near real-time)

GitHub sends a POST to your endpoint when code is pushed. The API triggers a `git pull` in response.

1. Set `KYS_SYNC_MODE=webhook` and `KYS_WEBHOOK_SECRET=your-secret` in your config.

2. In GitHub, go to your knowledge repo > Settings > Webhooks > Add webhook:
   - **Payload URL**: `https://kys.your-domain.com/api/sync/webhook`
   - **Content type**: `application/json`
   - **Secret**: Same value as `KYS_WEBHOOK_SECRET`
   - **Events**: Just the push event

3. Updates will propagate within seconds of a push.

### Kafka (enterprise event bus)

For organizations that already have a Kafka-based event bus where repo updates are published:

1. Set `KYS_SYNC_MODE=kafka` and the Kafka connection variables.
2. The Go service consumes messages from the configured topic.
3. Each message triggers a `git pull` in the sync sidecar.

Expected message format (flexible — any JSON with a `repo` or `branch` field):
```json
{"repo": "your-org/your-docs", "branch": "main", "commit": "abc123"}
```

## Production Hardening

### Checklist

- [ ] **Set API keys** — Never deploy with `KYS_API_KEYS` empty
- [ ] **Use a secrets manager** — External Secrets Operator + your cloud's secret store
- [ ] **Enable TLS** — Via Ingress with cert-manager or cloud-managed certificates
- [ ] **Restrict CORS** — Set `KYS_CORS_ORIGINS` to your specific frontend domain(s)
- [ ] **Set resource limits** — The default limits are conservative; adjust based on observed usage
- [ ] **Configure HPA** — Review min/max replicas for your expected load
- [ ] **Set up monitoring** — Scrape `/healthz` and `/readyz` with your monitoring stack
- [ ] **Log aggregation** — Both services output structured JSON logs, ready for Datadog/Loki/CloudWatch
- [ ] **Network policy** — Restrict which pods can talk to the agent port (8000 is pod-internal only)
- [ ] **Image scanning** — Scan your container images for vulnerabilities in your CI/CD pipeline
- [ ] **Pin image tags** — Don't use `:latest` in production; use SHA digests or semantic versions

### Network Policy (optional)

Restrict the agent container to only accept traffic from within the same pod:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: kys-agent-isolation
  namespace: kys
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: know-your-stuff
  policyTypes:
    - Ingress
  ingress:
    - ports:
        - port: 8080    # Only the API port is accessible from outside the pod
```

### Rolling Updates

The deployment is configured for zero-downtime updates:

```yaml
strategy:
  type: RollingUpdate
  rollingUpdate:
    maxSurge: 1          # Add 1 new pod before removing old ones
    maxUnavailable: 0    # Never have fewer than desired pods running
```

Combined with the PDB (`minAvailable: 1`), this ensures at least one pod is always serving traffic.

## CI/CD Pipeline

A typical GitHub Actions pipeline:

```yaml
name: Build and Deploy

on:
  push:
    branches: [main]

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Build API image
        run: docker build -t your-registry/kys-api:${{ github.sha }} ./api

      - name: Build Agent image
        run: docker build -t your-registry/kys-agent:${{ github.sha }} ./agent

      - name: Push images
        run: |
          docker push your-registry/kys-api:${{ github.sha }}
          docker push your-registry/kys-agent:${{ github.sha }}

      - name: Deploy to K8s
        run: |
          kubectl set image deployment/know-your-stuff \
            api=your-registry/kys-api:${{ github.sha }} \
            agent=your-registry/kys-agent:${{ github.sha }} \
            -n kys
```

## Troubleshooting

### Pods stuck in Init

```bash
# Check init container logs
kubectl -n kys logs <pod-name> -c init-knowledge

# Common causes:
# - KYS_KNOWLEDGE_REPO_URL is wrong or inaccessible
# - KYS_KNOWLEDGE_GIT_TOKEN is missing for a private repo
# - Network policy blocking outbound git clone
```

### Agent container CrashLoopBackOff

```bash
kubectl -n kys logs <pod-name> -c agent

# Common causes:
# - KYS_AGENT_LLM_API_KEY not set
# - KYS_AGENT_LLM_BASE_URL unreachable from the cluster
# - Python dependency issue (check Dockerfile)
```

### Readiness probe failing

```bash
kubectl -n kys describe pod <pod-name>

# The readyz endpoint checks:
# 1. Knowledge directory exists at KYS_KNOWLEDGE_LOCAL_PATH
# 2. Agent service responds at KYS_AGENT_URL/health
#
# If the agent takes too long to start, increase initialDelaySeconds
# in the readiness probe configuration.
```

### HPA not scaling

```bash
kubectl -n kys describe hpa know-your-stuff

# Check that the metrics server is installed:
kubectl top pods -n kys

# If metrics are unavailable, install metrics-server:
# https://github.com/kubernetes-sigs/metrics-server
```
