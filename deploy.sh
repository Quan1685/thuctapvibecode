#!/bin/bash

# Configuration
VPS_IP="103.118.29.65"
VPS_USER="root" # Change this if your user is different
REMOTE_DIR="~/booking-app"

echo "🚀 Starting deployment to $VPS_IP..."

# Step 1: Sync files to VPS (excluding node_modules and venv)
echo "📦 Syncing files..."
rsync -avz --exclude 'node_modules' --exclude '.venv' --exclude 'venv' --exclude '__pycache__' --exclude '.git' ./ $VPS_USER@$VPS_IP:$REMOTE_DIR

# Step 2: SSH into VPS and run Docker Compose
echo "🐳 Starting containers on VPS..."
ssh $VPS_USER@$VPS_IP "cd $REMOTE_DIR && docker compose up -d --build"

echo "✅ Deployment finished!"
echo "🔗 URL: http://$VPS_IP"
echo "🔗 Backend API Docs: http://$VPS_IP/api/docs"
