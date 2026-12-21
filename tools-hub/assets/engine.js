/* ZOPAIR tools — video engine (client side only).
   Two export paths:
   1) WebCodecs (VideoEncoder H.264) + mp4-muxer  -> real MP4, deterministic timing, fast.
      Audio is muxed only when the browser can encode AAC; otherwise the MP4 is silent.
   2) MediaRecorder over canvas.captureStream()   -> whatever container the browser supports
      (MP4 where available, otherwise WebM), real time, carries audio. */
(function () {
  var E = {};

  E.caps = async function () {
    var c = { webcodecs: false, avc: null, aac: false, recorder: [], recorderMp4: false, recorderMp4Audio: false, secure: !!window.isSecureContext };
    if (typeof VideoEncoder !== 'undefined' && window.isSecureContext) {
      var codecs = ['avc1.4D401F', 'avc1.640028', 'avc1.42E01F', 'avc1.42E01E'];
      for (var i = 0; i < codecs.length; i++) {
        try {
          var s = await VideoEncoder.isConfigSupported({ codec: codecs[i], width: 720, height: 1280, bitrate: 3000000, framerate: 30 });
          if (s && s.supported) { c.webcodecs = true; c.avc = codecs[i]; break; }
        } catch (e) {}
      }
      if (typeof AudioEncoder !== 'undefined') {
        try {
          var a = await AudioEncoder.isConfigSupported({ codec: 'mp4a.40.2', sampleRate: 48000, numberOfChannels: 2, bitrate: 128000 });
          c.aac = !!(a && a.supported);
        } catch (e) {}
      }
    }
    if (typeof MediaRecorder !== 'undefined') {
      var types = ['video/mp4;codecs=avc1.42E01E,mp4a.40.2', 'video/mp4;codecs=avc1.42E01E', 'video/mp4',
                   'video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm'];
      types.forEach(function (t) {
        try { if (MediaRecorder.isTypeSupported(t)) c.recorder.push(t); } catch (e) {}
      });
      c.recorderMp4 = c.recorder.some(function (t) { return t.indexOf('video/mp4') === 0; });
      c.recorderMp4Audio = c.recorder.some(function (t) { return t.indexOf('video/mp4') === 0 && t.indexOf('mp4a') > -1; });
    }
    return c;
  };

  E.decodeAudio = function (file) {
    return file.arrayBuffer().then(function (buf) {
      var AC = window.AudioContext || window.webkitAudioContext;
      var ac = new AC();
      return ac.decodeAudioData(buf).then(function (ab) { ac.close(); return ab; });
    });
  };

  /* ---------- path 1: WebCodecs -> MP4 ---------- */
  E.exportMp4 = async function (o) {
    var Mux = window.Mp4Muxer;
    if (!Mux) throw new Error('محرّك MP4 ماأتحمّلش');
    var target = new Mux.ArrayBufferTarget();
    var cfg = {
      target: target,
      video: { codec: 'avc', width: o.width, height: o.height },
      fastStart: 'in-memory'
    };
    var audioChunks = null;
    var useAudio = !!(o.audioBuffer && o.aac);
    if (useAudio) {
      cfg.audio = { codec: 'aac', sampleRate: o.audioBuffer.sampleRate, numberOfChannels: Math.min(2, o.audioBuffer.numberOfChannels) };
    }
    var muxer = new Mux.Muxer(cfg);
    var encErr = null;
    var venc = new VideoEncoder({
      output: function (chunk, meta) { muxer.addVideoChunk(chunk, meta); },
      error: function (e) { encErr = e; }
    });
    venc.configure({ codec: o.codec, width: o.width, height: o.height, bitrate: o.bitrate || 3000000, framerate: o.fps, latencyMode: 'quality' });

    var frames = Math.round(o.duration * o.fps);
    var t0 = performance.now();
    for (var i = 0; i < frames; i++) {
      if (encErr) throw encErr;
      o.drawFrame(i / o.fps);
      var vf = new VideoFrame(o.canvas, { timestamp: Math.round(i * 1e6 / o.fps), duration: Math.round(1e6 / o.fps) });
      venc.encode(vf, { keyFrame: i % (o.fps * 2) === 0 });
      vf.close();
      if (o.onProgress) o.onProgress((i + 1) / frames * (useAudio ? 0.85 : 0.95));
      if (i % 5 === 0) await new Promise(function (r) { setTimeout(r, 0); });
      if (venc.encodeQueueSize > 8) await new Promise(function (r) { setTimeout(r, 4); });
    }
    await venc.flush();
    venc.close();
    if (encErr) throw encErr;

    if (useAudio) {
      var ab = o.audioBuffer;
      var sr = ab.sampleRate;
      var chans = Math.min(2, ab.numberOfChannels);
      var data = [];
      for (var ch = 0; ch < chans; ch++) data.push(ab.getChannelData(ch));
      var aenc = new AudioEncoder({
        output: function (chunk, meta) { muxer.addAudioChunk(chunk, meta); },
        error: function (e) { encErr = e; }
      });
      aenc.configure({ codec: 'mp4a.40.2', sampleRate: sr, numberOfChannels: chans, bitrate: 128000 });
      var total = Math.min(ab.length, Math.floor(o.duration * sr));
      var step = 1024;
      for (var off = 0; off < total; off += step) {
        if (encErr) throw encErr;
        var n = Math.min(step, total - off);
        var planar = new Float32Array(n * chans);
        for (var c = 0; c < chans; c++) {
          planar.set(data[c].subarray(off, off + n), c * n);
        }
        var ad = new AudioData({
          format: 'f32-planar',
          sampleRate: sr,
          numberOfFrames: n,
          numberOfChannels: chans,
          timestamp: Math.round(off / sr * 1e6),
          data: planar
        });
        aenc.encode(ad);
        ad.close();
        if (o.onProgress) o.onProgress(0.85 + (off / total) * 0.1);
      }
      await aenc.flush();
      aenc.close();
    }

    muxer.finalize();
    if (o.onProgress) o.onProgress(1);
    return { blob: new Blob([target.buffer], { type: 'video/mp4' }), ext: 'mp4', mime: 'video/mp4', audio: useAudio, ms: Math.round(performance.now() - t0) };
  };

  /* ---------- path 2: MediaRecorder (real time, carries audio) ---------- */
  E.exportRecorder = async function (o) {
    if (typeof MediaRecorder === 'undefined') throw new Error('المتصفح مايدعمش MediaRecorder');
    var prefs = o.audioBuffer
      ? ['video/mp4;codecs=avc1.42E01E,mp4a.40.2', 'video/mp4;codecs=avc1.42E01E,opus', 'video/mp4',
         'video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm']
      : ['video/mp4;codecs=avc1.42E01E', 'video/mp4', 'video/webm;codecs=vp9', 'video/webm;codecs=vp8'];
    var mime = o.mimeType || null;
    for (var pi = 0; pi < prefs.length && !mime; pi++) {
      try { if (MediaRecorder.isTypeSupported(prefs[pi])) mime = prefs[pi]; } catch (e) {}
    }
    mime = mime || '';
    var stream = o.canvas.captureStream(o.fps || 30);
    var ac = null;
    if (o.audioBuffer) {
      var AC = window.AudioContext || window.webkitAudioContext;
      ac = new AC();
      var src = ac.createBufferSource();
      src.buffer = o.audioBuffer;
      src.loop = true;
      var dest = ac.createMediaStreamDestination();
      src.connect(dest);
      src.start();
      var track = dest.stream.getAudioTracks()[0];
      if (track) stream.addTrack(track);
    }
    var rec = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: o.bitrate || 3000000 });
    var chunks = [];
    rec.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data); };
    var done = new Promise(function (resolve) { rec.onstop = resolve; });
    rec.start(200);
    var start = performance.now();
    var dur = o.duration * 1000;
    await new Promise(function (resolve) {
      function tick() {
        var el = performance.now() - start;
        var t = Math.min(el / 1000, o.duration);
        o.drawFrame(t);
        if (o.onProgress) o.onProgress(Math.min(1, el / dur));
        if (el < dur) requestAnimationFrame(tick); else resolve();
      }
      requestAnimationFrame(tick);
    });
    rec.stop();
    await done;
    if (ac) ac.close();
    stream.getTracks().forEach(function (t) { t.stop(); });
    var type = chunks.length ? chunks[0].type : mime;
    var ext = type.indexOf('mp4') > -1 ? 'mp4' : 'webm';
    return { blob: new Blob(chunks, { type: type }), ext: ext, mime: type, audio: !!o.audioBuffer, ms: Math.round(performance.now() - start) };
  };

  /* ---------- helpers ---------- */
  E.fitCover = function (ctx, img, w, h) {
    var iw = img.width || img.videoWidth, ih = img.height || img.videoHeight;
    var scale = Math.max(w / iw, h / ih);
    var dw = iw * scale, dh = ih * scale;
    ctx.drawImage(img, (w - dw) / 2, (h - dh) / 2, dw, dh);
  };

  E.fitContain = function (ctx, img, w, h) {
    var iw = img.width || img.videoWidth, ih = img.height || img.videoHeight;
    var scale = Math.min(w / iw, h / ih);
    var dw = iw * scale, dh = ih * scale;
    ctx.drawImage(img, (w - dw) / 2, (h - dh) / 2, dw, dh);
  };

  E.wrapLines = function (ctx, text, maxWidth) {
    var words = String(text).split(/\s+/).filter(Boolean);
    var lines = [], cur = '';
    words.forEach(function (w) {
      var t = cur ? cur + ' ' + w : w;
      if (ctx.measureText(t).width <= maxWidth || !cur) cur = t;
      else { lines.push(cur); cur = w; }
    });
    if (cur) lines.push(cur);
    return lines;
  };

  E.wavFromBuffer = function (ab) {
    var chans = ab.numberOfChannels, sr = ab.sampleRate, len = ab.length;
    var data = [];
    for (var c = 0; c < chans; c++) data.push(ab.getChannelData(c));
    var bytes = 44 + len * chans * 2;
    var buf = new ArrayBuffer(bytes);
    var v = new DataView(buf);
    function str(off, s) { for (var i = 0; i < s.length; i++) v.setUint8(off + i, s.charCodeAt(i)); }
    str(0, 'RIFF'); v.setUint32(4, bytes - 8, true); str(8, 'WAVE');
    str(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, chans, true);
    v.setUint32(24, sr, true); v.setUint32(28, sr * chans * 2, true); v.setUint16(32, chans * 2, true); v.setUint16(34, 16, true);
    str(36, 'data'); v.setUint32(40, len * chans * 2, true);
    var off = 44;
    for (var i = 0; i < len; i++) {
      for (var c2 = 0; c2 < chans; c2++) {
        var s = Math.max(-1, Math.min(1, data[c2][i]));
        v.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7fff, true);
        off += 2;
      }
    }
    return new Blob([buf], { type: 'audio/wav' });
  };

  window.ENGINE = E;
})();
