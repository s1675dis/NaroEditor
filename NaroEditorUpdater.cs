// NaroEditorUpdater.cs  —  .NET Framework 4.x WinForms updater
// Compiled with:
//   csc.exe /target:winexe /optimize+ /reference:System.Windows.Forms.dll
//           /reference:System.Drawing.dll /win32icon:NaroEditor.ico
//           /out:dist\NaroEditorUpdater.exe NaroEditorUpdater.cs
//
// Usage (invoked by NaroEditor.exe):
//   NaroEditorUpdater.exe --pid <pid> --source <tmp_path> --target <target_path> --version <ver>
//
// The calling process (NaroEditor) has already downloaded the new EXE to
// <tmp_path>. This program waits for <pid> to exit, then replaces
// <target_path> with <tmp_path> and launches the updated NaroEditor.

using System;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("NaroEditorUpdater")]
[assembly: System.Reflection.AssemblyDescription("NaroEditor automatic updater")]
[assembly: System.Reflection.AssemblyProduct("NaroEditor")]
[assembly: System.Reflection.AssemblyVersion("1.3.0.0")]

namespace NaroEditorUpdater
{
    static class Program
    {
        [STAThread]
        static void Main(string[] args)
        {
            string pid = "0", source = "", target = "", version = "unknown";
            for (int i = 0; i + 1 < args.Length; i += 2)
            {
                switch (args[i])
                {
                    case "--pid":     pid     = args[i + 1]; break;
                    case "--source":  source  = args[i + 1]; break;
                    case "--target":  target  = args[i + 1]; break;
                    case "--version": version = args[i + 1]; break;
                }
            }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            int pidInt = 0;
            int.TryParse(pid, out pidInt);

            if (source == "" || target == "" || pidInt <= 0)
            {
                MessageBox.Show(
                    "引数が不足しています。",
                    "NaroEditorUpdater",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
                return;
            }

            Application.Run(new UpdaterForm(pidInt, source, target, version));
        }
    }

    sealed class UpdaterForm : Form
    {
        private readonly Label       _label;
        private readonly ProgressBar _bar;
        private readonly int    _pid;
        private readonly string _source, _target, _version;
        private readonly string _logPath;

        public UpdaterForm(int pid, string source, string target, string version)
        {
            _pid = pid;
            _source = Path.GetFullPath(source);
            _target = Path.GetFullPath(target);
            _version = version;
            _logPath = Path.Combine(
                Environment.GetEnvironmentVariable("APPDATA") ??
                    Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                "NaroEditor", "updater.log");

            Text            = "NaroEditor アップデート";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox     = false;
            MinimizeBox     = false;
            ControlBox      = false;
            ClientSize      = new System.Drawing.Size(440, 90);
            StartPosition   = FormStartPosition.CenterScreen;
            TopMost         = true;

            _label = new Label
            {
                AutoSize = false,
                Bounds   = new System.Drawing.Rectangle(20, 14, 400, 20),
                Text     = "NaroEditor の終了を待っています…",
            };
            _bar = new ProgressBar
            {
                Bounds                = new System.Drawing.Rectangle(20, 44, 400, 22),
                Style                 = ProgressBarStyle.Marquee,
                MarqueeAnimationSpeed = 30,
            };
            Controls.Add(_label);
            Controls.Add(_bar);

            Load += (s, e) => new Thread(Worker) { IsBackground = true }.Start();
        }

        void Log(string msg)
        {
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(_logPath));
                File.AppendAllText(
                    _logPath,
                    string.Format("[{0}] {1}\r\n", DateTime.Now.ToString("HH:mm:ss.fff"), msg),
                    System.Text.Encoding.UTF8);
            }
            catch { }
        }

        void SetStatus(string text, int progress)
        {
            if (InvokeRequired)
            {
                BeginInvoke((Action<string, int>)SetStatus, text, progress);
                return;
            }
            _label.Text = text;
            if (progress >= 0)
            {
                _bar.Style = ProgressBarStyle.Continuous;
                _bar.Value = Math.Min(Math.Max(progress, 0), 100);
            }
        }

        void WaitForEditor()
        {
            Process editor;
            try { editor = Process.GetProcessById(_pid); }
            catch (ArgumentException) { return; } // Already exited.
            using (editor)
            {
                if (!editor.WaitForExit(30000))
                    throw new TimeoutException("NaroEditor が終了しなかったため更新を中止しました。");
            }
        }

        void TryDelete(string path)
        {
            try { File.Delete(path); }
            catch (Exception ex) { Log("Cleanup failed: " + ex.Message); }
        }

        void Install(string backup)
        {
            // File.Replace requires files on the same volume, even for portable installs.
            string staged = backup + ".tmp";
            if (String.Equals(_source, _target, StringComparison.OrdinalIgnoreCase))
                throw new IOException("更新元と更新先が同じです。");
            try
            {
                File.Copy(_source, staged);
                for (int attempt = 1; ; attempt++)
                {
                    try
                    {
                        File.Replace(staged, _target, backup, true);
                        break;
                    }
                    catch (IOException ex)
                    {
                        if (attempt >= 5 || File.Exists(backup)) throw;
                        Log("Replace failed: " + ex.Message);
                        Thread.Sleep(1000);
                    }
                }
            }
            finally { TryDelete(staged); }
            TryDelete(_source);
        }

        void Restart()
        {
            string name = @"Local\NaroEditor.Ready." + Guid.NewGuid().ToString("N");
            using (var ready = new EventWaitHandle(false, EventResetMode.ManualReset, name))
            {
                var start = new ProcessStartInfo(_target)
                {
                    UseShellExecute = false,
                    WorkingDirectory = Path.GetDirectoryName(_target)
                };
                // Older editors also launch this updater with their onefile environment.
                // The new archive has the same path but its predecessor's _MEI is gone.
                start.EnvironmentVariables["PYINSTALLER_RESET_ENVIRONMENT"] = "1";
                start.EnvironmentVariables["NAROEDITOR_READY_EVENT"] = name;
                using (var child = Process.Start(start))
                {
                    Log("Restart PID=" + child.Id + ", PYINSTALLER_RESET_ENVIRONMENT=1");
                    var elapsed = Stopwatch.StartNew();
                    while (!ready.WaitOne(200))
                    {
                        if (child.HasExited)
                            throw new Exception("起動中に終了しました (終了コード " + child.ExitCode + ")。");
                        if (elapsed.ElapsedMilliseconds >= 60000)
                            throw new TimeoutException("起動完了を確認できませんでした。");
                    }
                }
            }
            Log("NaroEditor signalled ready.");
        }

        void Worker()
        {
            bool installed = false;
            string backup = _target + "." + Guid.NewGuid().ToString("N") + ".bak";
            try
            {
                Log("Updating " + _target + " to v" + _version + ", waiting for PID=" + _pid);
                WaitForEditor();
                SetStatus("NaroEditor v" + _version + " を適用中…", 50);
                Install(backup);
                installed = true;
                Log("Installed. Backup: " + backup);
                SetStatus("NaroEditor を再起動中…", 90);
                Restart();
                TryDelete(backup);
                SetStatus("アップデート完了", 100);
                BeginInvoke((Action)Close);
            }
            catch (Exception ex)
            {
                Log("EXCEPTION: " + ex);
                string message = installed
                    ? "更新は完了しましたが、再起動を確認できませんでした。\n起動していない場合は手動で起動してください。"
                    : "アップデートに失敗しました。";
                message += "\n\n" + ex.Message + "\n" + _target;
                if (File.Exists(backup)) message += "\n旧版のバックアップ: " + backup;
                BeginInvoke((Action)(() =>
                {
                    MessageBox.Show(this, message, "NaroEditor アップデート", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    Close();
                }));
            }
        }
    }
}
