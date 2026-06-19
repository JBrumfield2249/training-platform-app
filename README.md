# Brooklyn Training Platform (Deployable App)

## What this app includes
- Flask backend with SQLite persistence
- Multi-user login for Operator, Analyst, and Instructor roles
- Persistent progress tracking and certification scoring
- Instructor console with leaderboard and rollout readiness
- Polished role-based frontend experience
- Docker, Render, Azure App Service, and AWS Elastic Beanstalk starter files

## Seeded demo users
- Operator: operator@example.com / Operator123!
- Analyst: analyst@example.com / Analyst123!
- Instructor: instructor@example.com / Instructor123!

## Local run
```bash
cd deployable_training_platform_app
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
python backend/app.py
```
Then open [http://localhost:8000](http://localhost:8000).

## Docker run
```bash
docker compose up --build
```
Then open [http://localhost:8000](http://localhost:8000).

## Role-based UI notes
- Operator dashboard emphasizes alert recognition and action routing
- Analyst dashboard emphasizes score interpretation and trend validation
- Instructor dashboard exposes cohort metrics, leaderboard, and rollout readiness

## Deployment starters
- Render config: `infra/render.yaml`
- Azure App Service Bicep: `infra/azure_appservice_deploy.bicep`
- AWS Elastic Beanstalk starter: `infra/aws_elasticbeanstalk_starter.yaml`
