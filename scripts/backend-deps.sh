# Shared by dev.sh and serve.sh. BACKEND and log come from the caller.
ensure_backend() {
  local profile="$1" venv="$BACKEND/.venv" package="$BACKEND"
  local stamp="$venv/.installed-requirements" signature
  if [[ ! -x "$venv/bin/python" ]]; then
    log "Creating Python virtualenv"
    python3 -m venv "$venv"
    "$venv/bin/python" -m pip install --quiet --upgrade pip
  fi

  signature="$profile $(cksum < "$BACKEND/pyproject.toml")"
  if [[ -x "$venv/bin/uvicorn" && -f "$stamp" && "$(<"$stamp")" == "$signature" ]]; then
    return
  fi

  log "Installing backend dependencies"
  if [[ "$profile" == dev ]]; then
    package+="[dev]"
  fi
  rm -f "$stamp"
  "$venv/bin/python" -m pip install --quiet -e "$package"
  printf '%s\n' "$signature" > "$stamp"
}
