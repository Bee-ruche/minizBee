# Sandbox Bee pour le fork miniz : compiler, tester, mesurer et fuzzer le code des contributions
# sans réseau ni secret. Fork indépendant, non affilié au projet miniz.
#
# Build (once, with network, before any project code has run in the clone):
#   docker build -t bee-miniz bee/sandbox
# Use, from the root of the clone (no network, no capability; only the clone is mounted, in /travail,
# with .git, the agent instructions, the CI and this folder read-only; bee is mounted over itself so
# that it cannot be renamed). Not run where this was written: no Docker daemon there.
#   docker run --rm -it --network none --cap-drop ALL --security-opt no-new-privileges \
#     --mount type=bind,source="$PWD",target=/travail \
#     --mount type=bind,source="$PWD/.git",target=/travail/.git,readonly \
#     --mount type=bind,source="$PWD/.github",target=/travail/.github,readonly \
#     --mount type=bind,source="$PWD/AGENTS.md",target=/travail/AGENTS.md,readonly \
#     --mount type=bind,source="$PWD/CLAUDE.md",target=/travail/CLAUDE.md,readonly \
#     --mount type=bind,source="$PWD/bee",target=/travail/bee \
#     --mount type=bind,source="$PWD/bee/sandbox",target=/travail/bee/sandbox,readonly \
#     -w /travail bee-miniz bash
#
# Les outils correspondent à ceux de la CI (ubuntu-24.04) : gcc 13, clang 18 avec son runtime libFuzzer
# (libclang-rt-18-dev), valgrind, cmake, make, zlib1g-dev (la référence des tests différentiels),
# python3 avec PyYAML. Rien n'est téléchargé à l'exécution.
#
# Image de base : ubuntu:24.04, la version de la CI, ÉPINGLÉE PAR SON EMPREINTE (l'index multi-plateforme),
# la même que l'image commune du juge (tools/judge/Dockerfile.base de la ruche) : même système de base. Lue
# par mirror.gcr.io, le miroir de Docker Hub. Le lanceur local de la ruche refuse un FROM non
# épinglé. Tout changement d'empreinte se justifie en relecture (docker buildx imagetools inspect <image>).
FROM mirror.gcr.io/library/ubuntu@sha256:24737cef17f4e22b1977df7d9a05e77c4e28b7da5b8911f8d8ccda136bf3573c

ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential cmake make git ca-certificates \
      clang-18 libclang-rt-18-dev \
      valgrind \
      zlib1g-dev \
      python3 python3-yaml \
 && ln -s /usr/bin/clang-18 /usr/local/bin/clang \
 && ln -s /usr/bin/clang++-18 /usr/local/bin/clang++ \
 && rm -rf /var/lib/apt/lists/*

# Utilisateur sans privilège. L'UID 1000 correspond au premier utilisateur de la plupart des postes
# Linux, ce qui garde les fichiers créés dans /travail lisibles hors du conteneur.
RUN userdel -r ubuntu 2>/dev/null || true \
 && useradd --create-home --uid 1000 --shell /bin/bash bee
USER bee
# Le dépôt monté appartient à l'hôte : git doit l'accepter (sinon « dubious ownership »).
RUN git config --global --add safe.directory /travail
ENV CC=gcc CLANG=clang PYTHONDONTWRITEBYTECODE=1
WORKDIR /travail
CMD ["bash"]
