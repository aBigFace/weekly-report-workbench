#!/bin/bash
# Double-click in Finder, or run: bash start-mac.command
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

find_python() {
  local candidate path mode
  for mode in ready basic; do
  for candidate in python3.13 python3.12 python3.11 python3.10 python3.9 python3 python /usr/bin/python3; do
    path="$(command -v "$candidate" 2>/dev/null)" || continue
    # The macOS system shim may prompt for Command Line Tools.
    if [ "$path" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1; then
      continue
    fi
    if "$path" -c 'import sys, venv, ensurepip; sys.exit(0 if sys.version_info >= (3,9) else 1)' >/dev/null 2>&1; then
      if [ "$mode" = ready ] && ! "$path" -c 'import flask, requests' >/dev/null 2>&1; then
        continue
      fi
      PYTHON_BIN="$path"
      return 0
    fi
  done
  done
  return 1
}

if ! find_python; then
  echo "未找到带 venv 的 Python 3.9 或更新版本。建议 Python 3.12。"
  if command -v brew >/dev/null 2>&1; then
    read -r -p "是否通过 Homebrew 安装 Python 3.12？[y/N] " answer
    case "$answer" in
      y|Y) brew install python@3.12 || { echo "安装失败。"; read -r -p "按回车关闭。"; exit 1; }
           export PATH="$(brew --prefix python@3.12)/bin:$(brew --prefix python@3.12)/libexec/bin:$PATH" ;;
      *) echo "请从 https://www.python.org/downloads/macos/ 安装后重新启动。"; read -r -p "按回车关闭。"; exit 1 ;;
    esac
  else
    echo "请从 https://www.python.org/downloads/macos/ 安装 Python 3.12 后重新启动。"
    read -r -p "按回车关闭。"
    exit 1
  fi
  if ! find_python; then
    echo "安装后仍未找到可用 Python，请重新打开终端或检查安装。"
    read -r -p "按回车关闭。"
    exit 1
  fi
fi
echo "使用 Python：$PYTHON_BIN"
"$PYTHON_BIN" launch.py
result=$?
if [ "$result" -ne 0 ]; then
  read -r -p "启动失败，按回车关闭。"
fi
exit "$result"
