#
# Create development for iterating on `dotfiles` see `devcontainer.json` for options.
#

ARG VARIANT=ubuntu26.04
FROM mcr.microsoft.com/devcontainers/base:${VARIANT}
WORKDIR /src

RUN apt-get update \
    && apt-get install -y --no-install-recommends nano \
    && rm -rf /var/lib/apt/lists/*

RUN rm -f "$HOME/.profile"
