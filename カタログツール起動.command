# xattr -d com.apple.quarantine ファイルのフルパス
# chmod +x ファイルのフルパス

#!/bin/bash
# このファイルがあるディレクトリに移動
cd "$(dirname "$0")"

# このTerminalウィンドウを自動的に最小化(GUI起動直後)
osascript -e 'tell application "Terminal" to set miniaturized of front window to true' &

# 仮想環境を有効化（pyvenv エイリアスの実体を直接実行）
source "$HOME/python-work/venv/bin/activate"

# スクリプトを実行
python catalog_gui.py

# 終了コードを保存(直後でないと上書きされるため)
exit_code=$?

if [ $exit_code -eq 0 ]; then
    # 正常終了時：このTerminalウィンドウを自動的に閉じる
    osascript -e 'tell application "Terminal" to close (first window whose tty is "'"$(tty)"'")' &
    exit
else
    # エラー終了時：内容を確認できるようウィンドウを残す
    echo ""
    echo "=== エラーが発生しました(終了コード: $exit_code)。Enterキーを押すと閉じます ==="
    read
fi
