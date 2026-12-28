#!/bin/sh
# Run with sh, bash or zsh. Only the stub below can be invoked as topgrade.
set -eu
profile="$(dirname "$0")/../packages/macos/.config/profile.sh"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/topgrade" "$tmp/opt/ruby/bin/ruby" && rmdir "$tmp/opt/ruby/bin" "$tmp/opt/ruby" "$tmp/opt" "$tmp"' EXIT
mkdir -p "$tmp/opt/ruby/bin"
cat > "$tmp/topgrade" <<'EOF'
#!/bin/sh
printf '<%s>' "$@"
EOF
chmod +x "$tmp/topgrade"

check_args() {
    expected=$1
    shift
    actual=$(topgrade "$@")
    if [ "$actual" != "$expected" ]; then
        printf 'Expected %s, got %s\n' "$expected" "$actual" >&2
        exit 1
    fi
}

HOMEBREW_PREFIX=$tmp
(
    HOME=$tmp
    PATH=$tmp
    uname() { printf 'Darwin\n'; }
    # shellcheck source=packages/macos/.config/profile.sh
    . "$profile"
    check_args '<-vy><git_repos>' -vy git_repos
    check_args '<-ncvy><brew_formula>' -ncvy brew_formula
    check_args '<-vybrew_formula>' -vybrew_formula
    check_args '<-y>' -y
    check_args '<--yes><mise>' --yes mise
    check_args '<--yes=git_repos>' --yes=git_repos
    check_args '<--yes><mise><-rdry>' -rdry
    check_args '<--yes><mise><--dry-run>' --dry-run
)

# An Intel or custom Homebrew installation may not have run brew shellenv.
cat > "$tmp/opt/ruby/bin/ruby" <<'EOF'
#!/bin/sh
printf '%s' "$HOME/gems/bin"
EOF
chmod +x "$tmp/opt/ruby/bin/ruby"
(
    HOME=$tmp
    PATH=$tmp
    unset HOMEBREW_PREFIX PNPM_HOME
    uname() { printf 'Darwin\n'; }
    brew() { [ "$1" = --prefix ] && printf '%s\n' "$tmp"; }
    # shellcheck source=packages/macos/.config/profile.sh
    . "$profile"
    # shellcheck source=packages/macos/.config/profile.sh
    . "$profile"
    [ "$PATH" = "$tmp:$tmp/gems/bin" ]
    [ -z "${HOMEBREW_PREFIX+x}" ]
    PATH=$tmp
    HOMEBREW_PREFIX=$tmp/elsewhere
    # shellcheck source=packages/macos/.config/profile.sh
    . "$profile"
    [ "$PATH" = "$tmp" ]
)
