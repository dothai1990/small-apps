package com.family.nhacgio;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.media.RingtoneManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;

import java.io.File;
import java.util.Calendar;
import java.util.Locale;

/**
 * Đọc câu nhắc (giọng máy hoặc bản thu) qua luồng báo thức.
 * Chạy nền với thông báo nhỏ, đọc xong tự dừng.
 */
public class SpeakService extends Service {
    private static final String ACTION_PLAY = "com.family.nhacgio.PLAY";
    private static final String ACTION_STOP = "com.family.nhacgio.STOP";
    private static final String CHANNEL = "nhac";
    private static final int NOTIF_ID = 1;
    private static final long TTS_INIT_WAIT_MS = 8000;
    private static final long RINGTONE_MS = 3000;

    public static volatile boolean running;

    private final Handler h = new Handler(Looper.getMainLooper());
    private final Locale vi = new Locale("vi", "VN");

    private AudioManager am;
    private AudioFocusRequest focus;
    private PowerManager.WakeLock wakeLock;
    private TextToSpeech tts;
    private MediaPlayer mp;
    private Runnable ttsWatchdog;
    private boolean prepared;
    private int savedVolume = -1;
    private int gen;
    private int lastStartId;

    private int reminderId;
    private String text = "";
    private boolean voice;
    private int repeat = 2;
    private int gapSec = 10;
    private File voiceFile;

    /** Bật đọc một lần nhắc (dùng cả khi đến giờ và khi nghe thử). */
    public static void start(Context ctx, Reminder r) {
        Intent i = new Intent(ctx, SpeakService.class);
        i.setAction(ACTION_PLAY);
        i.putExtra("id", r.id);
        i.putExtra("text", r.text);
        i.putExtra("voice", r.isVoice());
        i.putExtra("repeat", r.repeatCount);
        i.putExtra("gap", r.gapSeconds);
        ctx.startForegroundService(i);
    }

    /** Trả lại âm lượng báo thức nếu lần đọc trước bị tắt giữa chừng. */
    public static void restoreLeftover(Context ctx) {
        if (running) {
            return;
        }
        int pending = Store.pendingVolume(ctx);
        if (pending < 0) {
            return;
        }
        try {
            AudioManager a = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
            a.setStreamVolume(AudioManager.STREAM_ALARM, pending, 0);
        } catch (SecurityException e) {
            // đang ở chế độ không làm phiền: để lần sau
            return;
        }
        Store.setPendingVolume(ctx, -1);
    }

    @Override
    public void onCreate() {
        super.onCreate();
        am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        lastStartId = startId;
        if (intent == null) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (ACTION_STOP.equals(intent.getAction())) {
            finishAll();
            return START_NOT_STICKY;
        }
        reminderId = intent.getIntExtra("id", -1);
        text = intent.getStringExtra("text");
        if (text == null) {
            text = "";
        }
        voice = intent.getBooleanExtra("voice", false);
        repeat = Math.max(1, Math.min(Reminder.MAX_REPEAT, intent.getIntExtra("repeat", 2)));
        gapSec = Math.max(1, Math.min(60, intent.getIntExtra("gap", 10)));
        goForeground();
        running = true;
        begin();
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        cleanup();
        super.onDestroy();
    }

    // ---------------------------------------------------------------- bắt đầu

    private void begin() {
        gen++;
        final int g = gen;
        h.removeCallbacksAndMessages(null);
        cancelCurrent();
        long limit = Math.min(15 * 60_000L, repeat * (gapSec + 25L) * 1000L + 30_000L);
        acquireWakeLock(limit);
        if (!prepared) {
            prepareAudio();
            prepared = true;
        }
        h.postDelayed(new Runnable() {
            @Override
            public void run() {
                if (g == gen) {
                    finishAll();
                }
            }
        }, limit);
        File f = Reminder.recFile(this, reminderId);
        // Cả hai kiểu giọng đều dùng giọng máy để báo giờ trước.
        voiceFile = (voice && f.isFile() && f.length() > 0) ? f : null;
        playTts(g);
    }

    // ---------------------------------------------------------------- báo giờ

    private static final String[] DIGIT = {
            "không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"
    };

    /** Số 1..59 đọc bằng chữ. */
    static String numberWords(int n) {
        if (n < 10) {
            return DIGIT[n];
        }
        int tens = n / 10;
        int unit = n % 10;
        String head = tens == 1 ? "mười" : DIGIT[tens] + " mươi";
        if (unit == 0) {
            return head;
        }
        String tail;
        if (unit == 1 && tens > 1) {
            tail = "mốt";
        } else if (unit == 5) {
            tail = "lăm";
        } else {
            tail = DIGIT[unit];
        }
        return head + " " + tail;
    }

    /** "Bây giờ là bảy giờ mười hai phút." theo giờ thật lúc đọc (kiểu 24 giờ). */
    static String timePhrase(Calendar c) {
        int h = c.get(Calendar.HOUR_OF_DAY);
        int m = c.get(Calendar.MINUTE);
        String s = "Bây giờ là " + numberWords(h) + " giờ";
        s += m == 0 ? " đúng." : " " + numberWords(m) + " phút.";
        return s;
    }

    private String spokenText() {
        String t = timePhrase(Calendar.getInstance());
        return text.isEmpty() ? t : t + " " + text;
    }

    /** Không đọc được giờ: vẫn phát bản thu nếu có, không thì phát chuông. */
    private void fallback(int g) {
        if (voiceFile != null) {
            cancelCurrent();
            voiceOnce(g, 0, voiceFile);
        } else {
            ringOnce(g, 0);
        }
    }

    /** Lần đọc thứ i với bản thu: báo giờ bằng giọng máy, xong phát bản thu. */
    private void voiceStep(int g, int i) {
        if (g != gen) {
            return;
        }
        if (tts == null) {
            voiceOnce(g, i, voiceFile);
            return;
        }
        try {
            Bundle params = new Bundle();
            params.putInt(TextToSpeech.Engine.KEY_PARAM_STREAM, AudioManager.STREAM_ALARM);
            String phrase = timePhrase(Calendar.getInstance());
            if (tts.speak(phrase, TextToSpeech.QUEUE_FLUSH, params, "t" + i)
                    != TextToSpeech.SUCCESS) {
                voiceOnce(g, i, voiceFile);
            }
        } catch (RuntimeException e) {
            voiceOnce(g, i, voiceFile);
        }
    }

    private void listenVoice(final int g) {
        final TextToSpeech mine = tts;
        tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override
            public void onStart(String id) {
            }

            @Override
            public void onDone(String id) {
                next(id);
            }

            @Override
            public void onError(String id) {
                next(id);
            }

            private void next(final String id) {
                if (id == null || !id.startsWith("t")) {
                    return;
                }
                final int i;
                try {
                    i = Integer.parseInt(id.substring(1));
                } catch (NumberFormatException e) {
                    return;
                }
                h.post(new Runnable() {
                    @Override
                    public void run() {
                        if (g == gen && tts == mine && voiceFile != null) {
                            voiceOnce(g, i, voiceFile);
                        }
                    }
                });
            }
        });
    }

    private AudioAttributes alarmAttrs() {
        return new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ALARM)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .build();
    }

    private void prepareAudio() {
        int max = am.getStreamMaxVolume(AudioManager.STREAM_ALARM);
        int pending = Store.pendingVolume(this);
        savedVolume = pending >= 0 ? pending : am.getStreamVolume(AudioManager.STREAM_ALARM);
        Store.setPendingVolume(this, savedVolume);
        int target = Math.max(1, Math.round(max * Store.volume(this) / 100f));
        try {
            am.setStreamVolume(AudioManager.STREAM_ALARM, target, 0);
        } catch (SecurityException e) {
            // chế độ không làm phiền: vẫn đọc ở âm lượng hiện có
        }
        focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
                .setAudioAttributes(alarmAttrs())
                .setOnAudioFocusChangeListener(new AudioManager.OnAudioFocusChangeListener() {
                    @Override
                    public void onAudioFocusChange(int change) {
                    }
                })
                .build();
        try {
            am.requestAudioFocus(focus);
        } catch (RuntimeException e) {
            focus = null;
        }
    }

    // ---------------------------------------------------------------- giọng máy

    private void playTts(final int g) {
        final boolean[] ready = {false};
        ttsWatchdog = new Runnable() {
            @Override
            public void run() {
                if (g == gen && !ready[0]) {
                    ready[0] = true;
                    fallback(g);
                }
            }
        };
        h.postDelayed(ttsWatchdog, TTS_INIT_WAIT_MS);
        try {
            tts = new TextToSpeech(getApplicationContext(), new TextToSpeech.OnInitListener() {
                @Override
                public void onInit(int status) {
                    // chỉ xử lý lần đầu: sau khi đã chuyển sang chuông thì bỏ qua
                    if (ready[0]) {
                        return;
                    }
                    ready[0] = true;
                    onTtsInit(g, status);
                }
            });
        } catch (RuntimeException e) {
            h.removeCallbacks(ttsWatchdog);
            fallback(g);
        }
    }

    private void onTtsInit(int g, int status) {
        if (g != gen) {
            return;
        }
        h.removeCallbacks(ttsWatchdog);
        if (status != TextToSpeech.SUCCESS || tts == null) {
            fallback(g);
            return;
        }
        try {
            tts.setAudioAttributes(alarmAttrs());
            if (tts.isLanguageAvailable(vi) < TextToSpeech.LANG_AVAILABLE
                    || tts.setLanguage(vi) < TextToSpeech.LANG_AVAILABLE) {
                fallback(g);
                return;
            }
            if (voiceFile != null) {
                listenVoice(g);
                voiceStep(g, 0);
                return;
            }
            listen(g);
            ttsStep(g, 0);
        } catch (RuntimeException e) {
            fallback(g);
        }
    }

    /**
     * Đọc lần thứ i. Mỗi lần lấy giờ ngay lúc đọc, nên lặp nhiều lần
     * với khoảng nghỉ dài vẫn báo đúng giờ.
     */
    private void ttsStep(int g, int i) {
        if (g != gen || tts == null) {
            return;
        }
        boolean ok;
        try {
            Bundle params = new Bundle();
            params.putInt(TextToSpeech.Engine.KEY_PARAM_STREAM, AudioManager.STREAM_ALARM);
            ok = tts.speak(spokenText(), TextToSpeech.QUEUE_FLUSH, params, "u" + i)
                    == TextToSpeech.SUCCESS;
        } catch (RuntimeException e) {
            ok = false;
        }
        if (!ok) {
            if (i == 0) {
                cancelCurrent();
                ringOnce(g, 0);
            } else {
                finishAll();
            }
        }
    }

    private void listen(final int g) {
        final int[] done = {0};
        final TextToSpeech mine = tts;
        tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override
            public void onStart(String id) {
            }

            @Override
            public void onDone(String id) {
                done[0]++;
                after(id, false);
            }

            @Override
            public void onError(String id) {
                after(id, true);
            }

            private void after(final String id, final boolean error) {
                if (id == null || !id.startsWith("u")) {
                    return;
                }
                final int i;
                try {
                    i = Integer.parseInt(id.substring(1));
                } catch (NumberFormatException e) {
                    return;
                }
                h.post(new Runnable() {
                    @Override
                    public void run() {
                        // tts == mine: bỏ qua lỗi đến muộn sau khi đã chuyển sang chuông
                        if (g != gen || tts != mine) {
                            return;
                        }
                        if (error && done[0] == 0) {
                            cancelCurrent();
                            ringOnce(g, 0);
                            return;
                        }
                        if (i + 1 >= repeat) {
                            finishAll();
                            return;
                        }
                        h.postDelayed(new Runnable() {
                            @Override
                            public void run() {
                                ttsStep(g, i + 1);
                            }
                        }, gapSec * 1000L);
                    }
                });
            }
        });
    }

    // ---------------------------------------------------------------- bản thu

    private void voiceOnce(final int g, final int i, final File f) {
        if (g != gen) {
            return;
        }
        try {
            releasePlayer();
            MediaPlayer m = new MediaPlayer();
            mp = m;
            m.setAudioAttributes(alarmAttrs());
            m.setDataSource(f.getAbsolutePath());
            m.setOnPreparedListener(new MediaPlayer.OnPreparedListener() {
                @Override
                public void onPrepared(MediaPlayer p) {
                    p.start();
                }
            });
            m.setOnCompletionListener(new MediaPlayer.OnCompletionListener() {
                @Override
                public void onCompletion(MediaPlayer p) {
                    if (g != gen) {
                        return;
                    }
                    releasePlayer();
                    if (i + 1 < repeat) {
                        h.postDelayed(new Runnable() {
                            @Override
                            public void run() {
                                voiceStep(g, i + 1);
                            }
                        }, gapSec * 1000L);
                    } else {
                        finishAll();
                    }
                }
            });
            m.setOnErrorListener(new MediaPlayer.OnErrorListener() {
                @Override
                public boolean onError(MediaPlayer p, int what, int extra) {
                    if (g == gen) {
                        // bản thu hỏng: đọc giờ + câu nhắc bằng giọng máy
                        voiceFile = null;
                        cancelCurrent();
                        playTts(g);
                    }
                    return true;
                }
            });
            m.prepareAsync();
        } catch (Exception e) {
            voiceFile = null;
            cancelCurrent();
            playTts(g);
        }
    }

    // ---------------------------------------------------------------- chuông dự phòng

    private void ringOnce(final int g, final int i) {
        if (g != gen) {
            return;
        }
        try {
            cancelCurrent();
            Uri uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM);
            if (uri == null) {
                uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION);
            }
            if (uri == null) {
                uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE);
            }
            MediaPlayer m = new MediaPlayer();
            mp = m;
            m.setAudioAttributes(alarmAttrs());
            m.setDataSource(this, uri);
            m.setLooping(false);
            m.setOnPreparedListener(new MediaPlayer.OnPreparedListener() {
                @Override
                public void onPrepared(MediaPlayer p) {
                    p.start();
                }
            });
            m.setOnErrorListener(new MediaPlayer.OnErrorListener() {
                @Override
                public boolean onError(MediaPlayer p, int what, int extra) {
                    return true;
                }
            });
            m.prepareAsync();
            h.postDelayed(new Runnable() {
                @Override
                public void run() {
                    if (g != gen) {
                        return;
                    }
                    releasePlayer();
                    if (i + 1 < repeat) {
                        h.postDelayed(new Runnable() {
                            @Override
                            public void run() {
                                ringOnce(g, i + 1);
                            }
                        }, gapSec * 1000L);
                    } else {
                        finishAll();
                    }
                }
            }, RINGTONE_MS);
        } catch (Exception e) {
            finishAll();
        }
    }

    // ---------------------------------------------------------------- kết thúc

    private void releasePlayer() {
        if (mp != null) {
            try {
                mp.stop();
            } catch (RuntimeException e) {
                // chưa phát: bỏ qua
            }
            try {
                mp.release();
            } catch (RuntimeException e) {
                // bỏ qua
            }
            mp = null;
        }
    }

    private void cancelCurrent() {
        if (ttsWatchdog != null) {
            h.removeCallbacks(ttsWatchdog);
            ttsWatchdog = null;
        }
        if (tts != null) {
            try {
                tts.stop();
                tts.shutdown();
            } catch (RuntimeException e) {
                // bỏ qua
            }
            tts = null;
        }
        releasePlayer();
    }

    private void cleanup() {
        gen++;
        h.removeCallbacksAndMessages(null);
        cancelCurrent();
        if (prepared) {
            if (savedVolume >= 0) {
                try {
                    am.setStreamVolume(AudioManager.STREAM_ALARM, savedVolume, 0);
                    Store.setPendingVolume(this, -1);
                } catch (SecurityException e) {
                    // giữ lại để trả sau
                }
            }
            if (focus != null) {
                try {
                    am.abandonAudioFocusRequest(focus);
                } catch (RuntimeException e) {
                    // bỏ qua
                }
                focus = null;
            }
            prepared = false;
        }
        if (wakeLock != null && wakeLock.isHeld()) {
            wakeLock.release();
        }
        running = false;
    }

    private void finishAll() {
        cleanup();
        stopForeground(Service.STOP_FOREGROUND_REMOVE);
        // không dừng nếu đã có lần nhắc mới gửi tới sau
        stopSelf(lastStartId);
    }

    private void acquireWakeLock(long ms) {
        if (wakeLock == null) {
            PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "nhacgio:speak");
            wakeLock.setReferenceCounted(false);
        }
        wakeLock.acquire(ms + 10_000L);
    }

    // ---------------------------------------------------------------- thông báo

    @SuppressWarnings("deprecation")
    private void goForeground() {
        NotificationManager nm =
                (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        NotificationChannel ch = new NotificationChannel(
                CHANNEL, "Đang nhắc", NotificationManager.IMPORTANCE_LOW);
        ch.setSound(null, null);
        ch.setShowBadge(false);
        nm.createNotificationChannel(ch);

        Intent stop = new Intent(this, SpeakService.class);
        stop.setAction(ACTION_STOP);
        PendingIntent stopPi = PendingIntent.getService(
                this, 1, stop, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        PendingIntent openPi = PendingIntent.getActivity(
                this, 2, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);

        Notification n = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_bell)
                .setContentTitle("Nhắc giờ")
                .setContentText(spokenText())
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setContentIntent(openPi)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setCategory(Notification.CATEGORY_SERVICE)
                .addAction(0, "Dừng", stopPi)
                .build();
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIF_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        } else {
            startForeground(NOTIF_ID, n);
        }
    }
}
