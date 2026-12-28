#!/bin/sh
# Run with sh, bash or zsh. Only the stub below can be invoked as topgrade.
set -eu
profile="$(dirname "$0")/../packages/macos/.config/profile.sh"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/topgrade" && rmdir "$tmp"' EXIT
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

(
    HOME=$tmp
    HOMEBREW_PREFIX=$tmp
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
