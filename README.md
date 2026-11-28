# Private Jet Tracker

A public-facing private aircraft tracking project built with a Next.js/MapLibre frontend and a FastAPI/PostgreSQL backend.

## Current project package

The deploy-ready source package is available in the project conversation as `private-jet-tracker-deploy.zip`. It includes the web app, API, ingestion worker, PostgreSQL schema, Docker configuration, and Render Blueprint configuration.

## Deployment architecture

- `web`: Next.js frontend
- `api`: FastAPI backend
- `worker`: ADS-B polling and flight detection
- `db`: PostgreSQL

## Important

The application is not deployed yet. Before public launch, configure database credentials, an admin token, map style/provider settings, and confirm the data provider's current terms and request limits. Aircraft position and owner attribution can be incomplete or inaccurate; do not present inferred ownership or airport matching as confirmed facts.

## Data and privacy

Respect source licensing and attribution requirements. The deployment configuration defaults to honoring LADD/PIA privacy filtering.


Historical flight records are queried from the public adsb.aero archive API (`https://adsb.aero/api/docs`). The archive currently reports coverage from 2025-01-01 through 2026-05-01. Searches are by aircraft registration prefix; coverage is incomplete and aircraft movement does not identify passengers.
