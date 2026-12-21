# NaroEditor

小説家になろう・カクヨム・Pixiv 向けルビ・傍点記法に対応した、Windows 用日本語テキストエディターです。

## インストール

[Releases](https://github.com/s1675dis/NaroEditor/releases) ページから最新の `NaroEditor.exe` をダウンロードして実行してください。インストール不要です。

起動時に実行に必要なファイルを一時フォルダに展開します。更新の確認は起動時に自動で行い、「ヘルプ」からも実行できます。更新を選ぶと、未保存の原稿を確認してから再起動します。保存確認でキャンセルすると更新も中止します。

## 機能

- **マルチタブ / 分割ペイン** — タブを左右・上下に分割して同時編集
- **プロジェクトツリー** — フォルダをプロジェクトとして登録し、ファイルをツリー表示。エクスプローラーの変更をリアルタイムで反映
- **ルビ・傍点の挿入** — なろう/カクヨム・Pixiv 形式に対応したショートカット挿入
- **リアルタイムプレビュー** — フロート / ドッキング切り替え可能。5テーマ対応（小説家になろう・カクヨム・Pixiv小説・Pixiv Fanbox）。25〜100% の表示倍率変更に対応
- **クラッシュリカバリー** — 30秒ごとに自動保存。強制終了後の次回起動時に未保存の内容を復元
- **文字コード自動判別** — UTF-8・Shift_JIS・EUC-JP などを自動検出して開く
- **文字数・行数カウント** — ステータスバーにリアルタイム表示
- **セッション復元** — 前回終了時のタブを次回起動時に自動で復元

## ショートカット一覧

### ファイル

| 操作 | ショートカット |
|---|---|
| 新規タブ | `Ctrl+N` |
| ファイルを開く | `Ctrl+O` |
| 上書き保存 | `Ctrl+S` |
| 名前を付けて保存 | `Ctrl+Shift+S` |
| 最新データをリロードする | `F5` |
| タブを閉じる | `Ctrl+W` |

「ファイル」→「最新データをリロードする」で、分割表示や背面のタブも含め、開いている全ファイルをディスクから読み込み直します。変更のあるタブごとに「保存」「変更を破棄」「キャンセル」を選べます。まだ保存先がないタブでは「保存」で保存先を選び、「変更を破棄」でタブを空にします。途中でキャンセルすると全体のリロードを中止します。

### 編集

| 操作 | ショートカット |
|---|---|
| 元に戻す | `Ctrl+Z` |
| やり直し | `Ctrl+Y` |
| 切り取り | `Ctrl+X` |
| コピー | `Ctrl+C` |
| 貼り付け | `Ctrl+V` |
| 引用符付き貼り付け | `Ctrl+Q` |
| 行削除 | `Ctrl+Enter` |
| すべて選択 | `Ctrl+A` |
| 書き換え禁止（読み取り専用） | `Ctrl+Shift+N` |
| 検索 | `Ctrl+F` |
| 置換 | `Ctrl+R` |

### テキスト変換

| 操作 | ショートカット |
|---|---|
| 小文字に変換 | `Ctrl+L` |
| 大文字に変換 | `Ctrl+Shift+L` |
| 半角に変換 | `Ctrl+G` |
| 全角に変換 | `Ctrl+Shift+G` |
| 空白インデント | `Ctrl+Shift+I` |
| 空白逆インデント | `Ctrl+Shift+U` |
| 改行削除 | `Ctrl+Shift+T` |

### 記法挿入

対象の文字を選択してからショートカットを押してください。未選択時や書き換え禁止のときは本文を変更しません。

| 操作 | ショートカット |
|---|---|
| ルビ（なろう / カクヨム） | `Alt+R` |
| ルビ（Pixiv） | `Alt+E` |
| 傍点（なろう / カクヨム） | `Alt+/` |
| 傍点（Pixiv） | `Alt+.` |

### 表示

| 操作 | ショートカット |
|---|---|
| プレビューの表示 / 非表示 | `Ctrl+Shift+P` |

### プロジェクトツリー

| 操作 | 方法 |
|---|---|
| ファイルを開く | クリック |
| フォルダの展開 / 折りたたみ | クリック |
| 名前を変更 | `F2` キー または右クリックメニュー |
| 新規フォルダ / ファイル作成 | 右クリックメニュー |
| 削除 | 右クリックメニュー |
| エクスプローラーで開く | 右クリックメニュー |

右クリックの「新規テキストファイルを作成」では名前だけを入力します。`.txt` は自動で付きます。既存のファイルは拡張子も含めて名前を変更できます。

### ファイルとフォルダの合計文字数

「表示」メニューの次の2項目は個別に切り替えられます。初期設定はどちらもオフです。

- **ファイル内の合計文字数をカウントする** — 各 `.txt` ファイル名の後ろに字数を表示します。フォルダ集計のチェックを外したファイルにも表示します。
- **フォルダ合計文字数を計算する** — フォルダ名の後ろに、サブフォルダ内も含めてチェックした `.txt` ファイルの合計を表示します。新しいファイルはチェック済みです。チェックの切り替えだけではファイルは開きません。

どちらの表示にも次のルールが適用されます。

- 集計には保存済みの内容を使います。編集中の変更は保存後に反映されます。機能のオン・オフとファイルごとの選択は次回起動時も引き継ぎます。
- 通常は `1234567字` と表示し、幅が足りないときは `123.5万字` や `1.2億字` のように丸めます。名前にマウスを合わせると全桁を確認できます。
- 集計中は `…`、読み取れなかった項目を除いて集計した場合は `※` を表示します。

## 設定ファイルの保存場所

`%APPDATA%\NaroEditor\config.json`

プロジェクトフォルダ、タブのセッション情報、ウィンドウ位置などが保存されます。

## 開発と検証

バージョンは `MAJOR.MINOR.PATCH` の順です。小さな修正では末尾、機能追加やマイナーチェンジでは中央、大規模な拡張では先頭を進め、下位の桁を 0 に戻します。

Windows で Python 3.14、PyInstaller 6.20.0、.NET Framework 4.x の C# コンパイラを使って検証しています。リポジトリ直下で次の PowerShell コマンドを実行します。

```powershell
python -m pip install -r requirements.txt PyInstaller==6.20.0
python -m unittest discover -s tests -v
$out = "dist\v1.5.0"
New-Item -ItemType Directory -Path $out -Force | Out-Null
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /target:winexe /optimize+ /codepage:65001 /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /win32icon:NaroEditor.ico "/out:$out\NaroEditorUpdater.exe" NaroEditorUpdater.cs
python -m PyInstaller --distpath $out NaroEditor.spec
& .\tests\verify_update.ps1 -OldExe "dist\NaroEditor.exe" -Build $out
```

最後のテストには旧版（v1.2.34）の EXE を指定します。テストは `tmp` 配下に旧版と新版のコピーを作り、設定を隔離して実際のウィンドウを開閉します。旧版からアップデータが引き継ぐ環境を再現し、展開先の変更、起動完了通知、置換後のファイルのハッシュを確認します。

Windows のフォントでプレビューの最終行の描画を確認する場合は、別の PowerShell セッションで次のテストを実行します。

```powershell
$env:QT_QPA_PLATFORM = "windows"
python -m unittest discover -s tests -p test_preview.py -v
```

自動更新には同じ GitHub Release に `NaroEditor.exe` と `NaroEditorUpdater.exe` の両方が必要です。実行ログは `%APPDATA%\NaroEditor\updater.log` に記録されます。起動を確認できなかった場合、旧版は本体と同じフォルダの `.bak` ファイルに残ります。

## 変更履歴

### v1.5.0

- プロジェクトツリーから新規テキストファイルを作る際、名前だけを入力し、拡張子 `.txt` を自動で付けるようにしました。
- 名前の変更中にツリーが更新されると、拡張子の追加などでアプリが終了する問題を修正しました。
- 各 `.txt` ファイル名の後ろに保存済みの字数を表示する設定を追加しました。
- 「ファイル」→「最新データをリロードする」（F5）で、未保存の変更を確認して全タブを読み込み直せるようにしました。

### v1.4.0

- プロジェクトツリーにフォルダごとの合計文字数を表示する機能を追加しました。対象のテキストファイルはチェックボックスで選択できます。

### v1.3.2

- 文字を選択せずに「校正」メニューを開くと、次に選択した文字が Alt+R、Alt+E、Alt+/、Alt+. のキー入力で上書きされる問題を修正しました。
- 「編集」「変換」メニューを閉じた後に、引用符付き貼り付けや大文字・小文字、全角・半角の変換ショートカットが使えなくなる問題も修正しました。

### v1.3.1

- 全5テーマで、長文の折り返しやルビを含めた表示の高さからスクロール範囲を計算するようにしました。独立ウィンドウとドッキング表示のどちらでも、原稿の末尾までスクロールできます。
- プレビューの末尾を表示しているときは、追記、倍率変更、ウィンドウのサイズ変更後も末尾を表示します。

### v1.3.0

- 更新後の自動再起動を復活。PyInstaller 6.9 以降は同じパスの EXE を子プロセスとして起動すると、旧版の展開先を再利用する場合があります。[公式の再起動手順](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#using-sys-executable-to-spawn-subprocesses-that-outlive-the-application-process-implementing-application-restart)に従い、新しいプロセスに `PYINSTALLER_RESET_ENVIRONMENT=1` を指定します。別の起動中のエディタが使う `_MEI*` フォルダの一括削除も廃止しました。
- 更新ファイルのサイズと、配布元が提供する場合は SHA-256 を照合。更新後は本体から画面の起動通知を受け取ってから旧版のバックアップを削除します。
- 保存失敗時に元の原稿と保存先を維持。文字コードで表現できない文字は警告し、UTF-8 での保存を案内します。
- 絵文字や補助漢字を含む文書の検索位置、正規表現の置換、書き換え禁止時の編集、連続入力時のプレビュー更新、分割ペインのアクティブタブ復元を修正しました。

> 過去の DLL エラーに関する記述は各版での調査経過です。v1.2.34 時点では自動再起動を停止していました。

### v1.2.22

- **診断**: アップデーター起動時の環境変数（TEMP/APPDATA/_MEIPASS2）と NaroEditor.exe パスをログに記録するよう変更。DLL 読み込みエラーの根本原因を特定するため

### v1.2.21

- **バグ修正**: 自動アップデート後に `Failed to load python DLL ... python314.dll` で起動できない問題を根本解決
  - `NaroEditor.spec` の `runtime_tmpdir` を `None` から `'%APPDATA%\NaroEditor\runtime'` に変更
  - PyInstaller ブートローダーは `%APPDATA%` を `ExpandEnvironmentStringsW` で展開するため、展開先が常に `%APPDATA%\NaroEditor\runtime\_MEI<hash>` に固定される
  - これにより `TEMP` 環境変数の値に完全に依存しなくなり、プロセス環境汚染の連鎖がどの状態でも DLL 読み込みに影響しなくなる
  - `_cleanup_mei_cache()`（Python）および `CleanupMeiPass()`（C#）を新しい展開先のスキャンに対応

### v1.2.20

- **バグ修正**: 自動アップデート後の起動時に `_MEI72042\python314.dll` の読み込みが失敗する問題を根本修正
  - **根本原因の特定**: v1.2.13 以前のコードが `TEMP` 環境変数を `AppData\Local\NaroEditor` に誤設定していた。この値がプロセス環境変数の連鎖を通じて引き継がれ続けていた。`GetTempPathW()` が `AppData\Local\NaroEditor` を返すため PyInstaller ブートローダーの展開先が `AppData\Local\NaroEditor\_MEI72042` になり、そこにある古い DLL を参照して失敗していた
  - NaroEditorUpdater が新 NaroEditor を起動する際に `UseShellExecute = true` を使用するよう変更。シェル（Explorer）の環境を引き継ぐため `TEMP` は常に正常な `AppData\Local\Temp` となり、旧プロセスからの環境汚染の連鎖を完全に断ち切る

### v1.2.19

- **コード整理**: v1.2.14 以前の廃止仕様に基づくコードを削除
  - v1.2.14 で修正済みの TEMP/TMP 強制上書きコードを `_launch_updater()` および NaroEditorUpdater から削除（TEMP は常に正常なため不要）
  - v1.2.16 で廃止した config.json 経由の `_meipass_cleanup` 連携に関する誤ったコメントを削除
  - 根本原因（PATH 汚染）判明後に不要となった `_MEIPASS2` 診断ログおよび TEMP/TMP 診断ログを NaroEditorUpdater から削除
  - `_cleanup_mei_cache()` および `CleanupMeiPass()` のコメントを実態に合わせて修正（「PyInstaller 6.x の永続キャッシュ」という誤った説明 → 「v1.2.13 以前の TEMP 誤設定による遺物の一回限りのクリーンアップ」）

### v1.2.18

- **バグ修正**: 自動アップデート後の起動時に `AppData\Local\NaroEditor\_MEI*\python314.dll` の読み込みが失敗する問題の根本原因を特定・修正
  - 根本原因: PyInstaller ブートローダーは起動時に展開先ディレクトリ（`_MEI*`）を `PATH` 環境変数の先頭に追加する。この変更済みの `PATH` がアップデーター経由で新 NaroEditor に引き継がれることで、新バージョン起動時に Windows が旧 `_MEI*` から `python314.dll` を検索し読み込みに失敗していた
  - `_launch_updater()` でアップデーター起動前に `PATH` から `_MEI*` を含むエントリをすべて除去するよう変更
  - NaroEditorUpdater でも新 NaroEditor 起動前に同様の `PATH` クリーンアップを実行するよう追加

### v1.2.17

- **バグ修正**: 自動アップデート後の起動時に `AppData\Local\NaroEditor\_MEI*\python314.dll` の読み込みが失敗する問題を再修正
  - v1.2.16 の修正（config.json 経由）はアップデーターの入れ替えタイミングの問題で v1.2.15→v1.2.16 の更新には適用されなかった
  - NaroEditorUpdater が新 NaroEditor.exe を起動する前に `%LOCALAPPDATA%\NaroEditor\_MEI*` ディレクトリをすべてスキャンして削除するよう変更。NaroEditor 終了後に実行されるため全キャッシュを安全に削除できる
  - NaroEditor 起動時にも同様のクリーンアップを実行するよう追加し、どちらかの経路で必ず旧キャッシュが消去される二重防衛とした

### v1.2.16

- **バグ修正**: 自動アップデート後の起動時に `AppData\Local\NaroEditor\_MEI*\python314.dll` の読み込みが失敗する問題を根本修正
  - PyInstaller 6.x は TEMP/TMP 環境変数に関わらず独自のキャッシュ機構で `_MEI*` フォルダを管理するため、環境変数での制御が効かなかった
  - NaroEditor が終了前に現在の展開ディレクトリ (`sys._MEIPASS`) を `config.json` の `_meipass_cleanup` キーに書き込むよう変更
  - NaroEditorUpdater が新 NaroEditor.exe 起動前に `config.json` からパスを読み取り、旧 `_MEI*` ディレクトリを削除してからキーをクリアするよう変更
  - これにより新バージョン起動時に旧キャッシュが参照されなくなり DLL 読み込みエラーが解消される

### v1.2.15

- **バグ修正**: 2ペイン時に一方のペインの最後のタブを閉じると、ウィンドウタイトルと文字数カウントが「NaroEditor」「0」に戻ったまま更新されない問題を修正
  - `_close_tab` がペインを削除した後に `_update_window_title()` / `_update_status()` / `_force_preview_update()` を呼んでいなかった。他のペイン削除パス（分割・結合・タブドロップ）はすべて正しく呼んでいたが、このパスのみ抜けていた

### v1.2.14

- **バグ修正**: アップデート後の起動時に `AppData\Local\NaroEditor\_MEI*\python314.dll` の読み込みが失敗する問題を修正
  - PyInstaller ブートローダーは `GetTempPathW()` で展開先フォルダを決定するが、古いコードが `AppData\Local\NaroEditor` フォルダを作成していた影響で `TEMP`/`TMP` 環境変数が誤ったパスに設定されていた場合に `_MEI*` フォルダがそこに作られ、起動失敗していた
  - Python 側の `_launch_updater()` で `env["TEMP"]` と `env["TMP"]` を `%LOCALAPPDATA%\Temp` に明示設定して Updater プロセスに渡すよう変更
  - C# Updater 側でも `Process.Start` 前に `psi.EnvironmentVariables["TEMP"]` と `psi.EnvironmentVariables["TMP"]` を同パスに設定するよう変更
  - 不要になった `AppData\Local\NaroEditor` フォルダ作成コード（誤ったコメント付き）を削除

### v1.2.13

- **バグ修正**: プレビューで短い文章（折り返しが多い場合）のスクロールが途中で終端になる問題を修正
  - `_sync_scene_rect` が `n × 行高さ` の数式で文書高さを推定していたため、折り返しのある行が多い場合に実際の高さより過小評価になっていた
  - `render_range` 実行後に `document().size()` で実測値（Qt がキャッシュ済みのため O(1)）を取得してシーンサイズおよびブラウザ高さを補正するよう変更
  - `documentSizeChanged` シグナルも実測値で `_sync_scene_rect` を更新するよう変更し、非同期シグナルによる高さの巻き戻しを防止

### v1.2.12

- **バグ修正**: アップデート後の起動時に python DLL 読み込みが失敗する問題を再修正
  - C# アップデータで `ProcessStartInfo.EnvironmentVariables` に明示的な環境変数辞書を渡す方式に変更。`lpEnvironment=NULL`（親プロセス継承）では `_MEIPASS2` が残る場合があったため
  - Python 側の `_MEIPASS2` 除外フィルタを大文字小文字を問わない比較に変更
  - `NaroEditorUpdater.py`（旧 Python 版アップデータ）および `NaroEditorUpdater.spec` を完全に削除（git 履歴からも除去）

### v1.2.11

- **バグ修正**: プレビュー画面でマウスホイールによるスクロールができなかった問題を修正
  - `_PreviewScaleView`（`QGraphicsView`）に `wheelEvent` を実装。ホイールイベントが `QGraphicsProxyWidget` 経由で内部の `QTextBrowser` に到達・消費されスクロールバーが動かなかった問題を解消

### v1.2.10

- **バグ修正**: アップデート後の起動時に python DLL 読み込みが失敗する問題を修正
  - C# アップデータが自身のプロセス環境から `_MEIPASS2` を `SetEnvironmentVariable` で明示的に削除するよう変更。これにより新 NaroEditor.exe が `CreateProcess` 経由でクリーンな環境を継承する
  - アップデータの動作ログを `%APPDATA%\NaroEditor\updater.log` に出力するよう追加（問題調査用）

### v1.2.9

- **テスト**: v1.2.8 アップデート機構の動作確認用リリース

### v1.2.8

- **バグ修正**: アップデート後の起動時に python DLL 読み込みが失敗する問題を修正
  - `subprocess.Popen(env=None)` では Win32 環境ブロックから `_MEIPASS2` が除去されないため、`env=` に明示的な辞書を渡して除外するよう変更
  - C# アップデータ側でも `UseShellExecute=false` + `_MEIPASS2` 削除を追加（二重防衛）
- **バグ修正**: 別ユーザー環境での起動時に `Could not create temporary directory!` エラーが発生する問題を修正
  - `runtime_tmpdir` にハードコードされたユーザー固有パスを指定していたため削除。PyInstaller がシステムの `%TEMP%` を自動使用するよう変更
- **バグ修正**: Windows ダークモード環境でプレビューの背景が黒くなる問題を修正
  - `QPalette.Base` ロールを各テーマの背景色で明示設定し、システムテーマに依存しないよう変更

### v1.2.7

- **バグ修正**: アップデート後の起動時に python DLL の読み込みが失敗する問題を修正
  - アップデータ起動前に `_MEIPASS2` 環境変数を削除し、新 NaroEditor.exe が旧 `_MEI*` フォルダを参照しないよう対処

### v1.2.6

- **バグ修正**: NaroEditorUpdater.exe が Windows Defender にウィルスとして誤検知される問題を修正
  - アップデータを PyInstaller（Python）から .NET Framework 4.x C# に書き直し、実行ファイルサイズを 12MB → 61KB に削減
  - ネットワーク処理（EXE ダウンロード）を NaroEditor 本体側に移管し、アップデータはファイル置換と再起動のみを担当するシンプルな実装に変更

### v1.2.5

- **アップデート機構を刷新**: NaroEditor.exe 内部でダウンロード・置換を行う方式から、独立したアップデータプロセス（NaroEditorUpdater.exe）を起動する方式に変更
  - 初回起動時に `%APPDATA%\NaroEditor\NaroEditorUpdater.exe` へ自動展開
  - アップデート時は NaroEditor が PID・URL・保存先をアップデータに渡して終了。アップデータが NaroEditor の終了を確認してからダウンロード・置換・再起動を実行
  - 異なるプロセスで動作するため PyInstaller の環境変数継承による DLL 読み込み失敗を根本解消

### v1.2.4

- **バグ修正**: 自動アップデート後の再起動時に Python DLL 読み込みが失敗する問題を修正
  - 更新スクリプトをバッチファイルから PowerShell に変更
  - `_MEIPASS2` 環境変数（PyInstaller が子プロセスに継承する旧展開フォルダのパス）を起動前にクリア
  - `Unblock-File` でダウンロードファイルの Zone.Identifier（Web マーク）を除去
  - `Start-Process` でクリーンなプロセスコンテキストから新バージョンを起動

### v1.2.3

- **バグ修正**: 自動アップデート後の再起動時に Python DLL の読み込みに失敗する問題を修正（旧バージョンの展開フォルダを更新前に削除するよう変更）

### v1.2.2

- **新機能**: 自動アップデート機能を追加。起動時に GitHub Releases を確認し、新バージョンがある場合はダウンロード・上書き更新を実行
- **新機能**: ヘルプメニューに「アップデートを確認」を追加。手動でアップデートを確認可能
- **バグ修正**: 傍点（なろう/カクヨム）を選択範囲に適用した際、改行やスペースにも傍点が振られていた問題を修正
- **パフォーマンス改善**: 文字入力時のプレビュー更新を高速化（同一行数の場合はドキュメント再構築をスキップ）

### v1.2.1

- **バグ修正**: 改行削除（非選択時）がアンドゥできなかった問題を修正
- **バグ修正**: 「名前を付けて保存」ダイアログをキャンセルしてもタブが閉じられていた問題を修正
- **バグ修正**: 2ペイン時にタブを閉じる・ドラッグ移動した際、空になった左ペインではなく右ペインに新規タブが開いていた問題を修正
- **バグ修正**: クラッシュ復元後の起動時に不要な空タブが追加されていた問題を修正
- **バグ修正**: フロートプレビューウィンドウが保存済みズーム倍率を無視して常に 880px で開いていた問題を修正

### v1.2.0

- **クラッシュリカバリー** — 30秒ごとに編集中の内容を自動保存。PCトラブルや強制終了後の次回起動時に、未保存の内容を復元するか選択できるダイアログを表示
- **プレビュー倍率変更** — プレビュー下部の `−` / `+` ボタンで表示倍率を 25% / 50% / 75% / 100% の4段階で変更可能。フォントは変えず全体を縮小。倍率はドック・フロートのウィンドウ幅に連動し、設定は次回起動時も記憶

### v1.1.0

- プレビューエンジンを QTextBrowser ベースに刷新（QtWebEngine 依存を廃止）
- 起動時のセッション復元を遅延処理に変更し、ウィンドウ表示を高速化
- 内部コードの整理・デッドコード除去

### v1.0.0

- 初回リリース

## ライセンス

このソフトウェアは [GNU General Public License v3.0](LICENSE) のもとで配布されています。

使用ライブラリ：
- [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) — GPL v3 / 商用ライセンス (Riverbank Computing)
- [Qt6](https://www.qt.io/) — LGPL v3 / 商用ライセンス (The Qt Company)
- [chardet](https://github.com/chardet/chardet) — LGPL v2.1
- Python 標準ライブラリ — PSF License
