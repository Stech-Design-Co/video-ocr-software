using System.Collections.Concurrent;
using System.Diagnostics;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace VideoOCR.Core;

/// <summary>The engine answered "no". Busy: a scan or download is in the way.</summary>
public sealed class EngineException(string message, bool busy = false) : Exception(message)
{
    public bool Busy { get; } = busy;
}

/// <summary>
/// The Python engine (modules/host.py) as a child process: one JSON object per line, commands on its stdin,
/// replies and events on its stdout. Its stderr goes to a log file. Windows ends it with the app (ChildJob).
/// </summary>
public sealed class EngineClient : IDisposable
{
    public const int Protocol = 1;
    const int TailLines = 12;

    readonly Process _process;
    readonly ChildJob _job = new();
    readonly StreamWriter _log;
    readonly Queue<string> _tail = new();
    readonly ConcurrentDictionary<int, TaskCompletionSource<JsonObject>> _waiting = new();
    readonly SemaphoreSlim _writing = new(1, 1);
    readonly TaskCompletionSource _begin = new();
    int _lastId;
    volatile bool _closing, _ended;

    /// <summary>Raised on a background thread, in the order the engine sent them.</summary>
    public event Action<JsonObject>? Event;

    /// <summary>The engine ended without being asked to. Raised once, on a background thread.</summary>
    public event Action? Died;

    public int ProcessId { get; }

    /// <summary>The last lines the engine wrote to its log, for the crash message.</summary>
    public string LogTail { get { lock (_tail) return string.Join(Environment.NewLine, _tail); } }

    /// <summary>Starts the engine. Subscribe to the events, then call Listen.</summary>
    public EngineClient(string exe, IEnumerable<string> args, string logPath)
    {
        var utf8 = new UTF8Encoding(false); // no byte-order mark: the engine would read it as part of the first line
        var info = new ProcessStartInfo(exe)
        {
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardInputEncoding = utf8, StandardOutputEncoding = utf8, StandardErrorEncoding = utf8,
            UseShellExecute = false, CreateNoWindow = true,
        };
        foreach (var a in args) info.ArgumentList.Add(a);
        Directory.CreateDirectory(Path.GetDirectoryName(logPath)!);
        _log = new StreamWriter(new FileStream(logPath, FileMode.Create, FileAccess.Write, FileShare.ReadWrite), utf8) { AutoFlush = true };
        try
        {
            _process = Process.Start(info)!;
        }
        catch
        {
            _log.Dispose();
            throw;
        }
        ProcessId = _process.Id;
        _job.Add(_process);
        _process.StandardInput.NewLine = "\n";
        _ = Task.Run(DrainErrorsAsync);
        _ = Task.Run(ReadAsync);
    }

    public void Listen() => _begin.TrySetResult();

    /// <summary>Sends a command and waits for its reply. Throws EngineException when the engine says no or ends.</summary>
    public async Task<JsonObject> AskAsync(string command, JsonObject? fields = null)
    {
        var message = fields ?? [];
        int id = Interlocked.Increment(ref _lastId);
        message["id"] = id;
        message["cmd"] = command;
        var reply = new TaskCompletionSource<JsonObject>(TaskCreationOptions.RunContinuationsAsynchronously);
        _waiting[id] = reply;
        await _writing.WaitAsync();
        try
        {
            if (_ended) throw new IOException();
            await _process.StandardInput.WriteLineAsync(message.ToJsonString());
            await _process.StandardInput.FlushAsync();
        }
        catch (Exception e) when (e is IOException or ObjectDisposedException or InvalidOperationException)
        {
            _waiting.TryRemove(id, out _);
            throw new EngineException("The engine is not running.");
        }
        finally
        {
            _writing.Release();
        }
        var r = await reply.Task;
        if (r["ok"]?.GetValue<bool>() == true) return r;
        throw new EngineException(r["error"]?.GetValue<string>() ?? "The engine gave no reason.",
                                  r["busy"]?.GetValue<bool>() == true);
    }

    async Task ReadAsync()
    {
        await _begin.Task;
        while (await _process.StandardOutput.ReadLineAsync() is { } line)
        {
            JsonObject? m = null;
            try { m = JsonNode.Parse(line) as JsonObject; }
            catch (JsonException) { }
            if (m is null) Note("not a message: " + line);
            else if (m.ContainsKey("event")) Event?.Invoke(m);
            else if (m["id"]?.GetValue<int>() is { } id && _waiting.TryRemove(id, out var reply)) reply.SetResult(m);
        }
        _ended = true;
        foreach (var id in _waiting.Keys)
            if (_waiting.TryRemove(id, out var reply)) reply.TrySetException(new EngineException("The engine stopped."));
        if (!_closing) Died?.Invoke();
    }

    async Task DrainErrorsAsync()
    {
        while (await _process.StandardError.ReadLineAsync() is { } line) Note(line);
    }

    void Note(string line)
    {
        lock (_tail)
        {
            _tail.Enqueue(line);
            if (_tail.Count > TailLines) _tail.Dequeue();
            try { _log.WriteLine(line); }
            catch (ObjectDisposedException) { }
        }
    }

    /// <summary>Asks the engine to stop, and ends it if it has not within 3 seconds.</summary>
    public async Task ShutdownAsync()
    {
        _closing = true;
        try
        {
            var stopped = _process.WaitForExitAsync();
            _ = AskAsync("shutdown").ContinueWith(t => _ = t.Exception, TaskScheduler.Default);
            await Task.WhenAny(stopped, Task.Delay(3000));
        }
        finally
        {
            Dispose();
        }
    }

    /// <summary>Ends the engine at once, and the model server with it.</summary>
    public void Dispose()
    {
        _closing = true;
        _begin.TrySetResult();
        _job.Dispose(); // kill-on-close takes the whole tree
        lock (_tail) _log.Dispose();
    }
}
