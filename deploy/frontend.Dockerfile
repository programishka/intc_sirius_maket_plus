FROM node:26-bookworm-slim@sha256:0042e17d232a87a2cd485be1da7900fca4d10a4ad11b29e9285da1d2e54798c9 AS base

WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
ENV NEXT_TELEMETRY_DISABLED=1
COPY . .

FROM base AS production
ARG DJANGO_INTERNAL_URL=http://backend:8000
ARG NEXT_PUBLIC_API_URL
RUN npm run build
ENV NODE_ENV=production
CMD ["npm", "run", "start", "--", "--hostname", "0.0.0.0"]

FROM base AS development
CMD ["npm", "run", "dev", "--", "--hostname", "0.0.0.0"]
