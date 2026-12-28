# Sourced from the common profile on macOS.
if [ "$(uname -s)" = Darwin ]; then
    if [ -d "$HOME/Library/pnpm" ] || [ -n "${PNPM_HOME:-}" ]; then
        export PNPM_HOME="${PNPM_HOME:-$HOME/Library/pnpm}"
        case ":${PATH}:" in
            *":$PNPM_HOME/bin:"*) ;;
            *) export PATH="$PATH:$PNPM_HOME/bin" ;;
        esac
    fi

    if [ -f "$HOME/vcpkg/.vcpkg-root" ]; then
        export VCPKG_ROOT="${VCPKG_ROOT:-$HOME/vcpkg}"
    fi

    # Follow Homebrew's Ruby ABI without activating Apple Ruby or a project shim.
    _brew_prefix=${HOMEBREW_PREFIX:-}
    if [ -z "$_brew_prefix" ] && command -v brew >/dev/null 2>&1; then
        _brew_prefix=$(brew --prefix 2>/dev/null) || _brew_prefix=
    fi
    if [ -z "$_brew_prefix" ]; then
        if [ -x /opt/homebrew/opt/ruby/bin/ruby ]; then
            _brew_prefix=/opt/homebrew
        else
            _brew_prefix=/usr/local
        fi
    fi
    if [ -x "$_brew_prefix/opt/ruby/bin/ruby" ]; then
        _gem_bin=$("$_brew_prefix/opt/ruby/bin/ruby" -rrubygems -e 'print Gem.user_dir + "/bin"')
        if [ -n "$_gem_bin" ]; then
            case ":${PATH}:" in
                *":$_gem_bin:"*) ;;
                *) export PATH="$PATH:$_gem_bin" ;;
            esac
        fi
        unset _gem_bin
    fi
    unset _brew_prefix

    # mas uses zsh with nounset. Give its Nix startup check an empty local
    # value off SSH. Limit unattended confirmation to mise unless overridden.
    topgrade() (
        export SSH_CONNECTION="${SSH_CONNECTION-}"
        for _tg_arg in "$@"; do
            case "$_tg_arg" in
                --) break ;;
                --yes|--yes=*) ;;
                --*) continue ;;
                -*y*)
                    # Only flags without values can precede y in a cluster.
                    # For example, -vy opts in but -rdry sets the run type.
                    _tg_flags=${_tg_arg#-}
                    case "${_tg_flags%%y*}" in
                        *[!tcnvkhV]*) continue ;;
                    esac
                    ;;
                *) continue ;;
            esac
            command topgrade "$@"
            return $?
        done
        command topgrade --yes mise "$@"
    )
fi
