package com.family.nhacgio;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.speech.tts.TextToSpeech;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

import java.util.Locale;

/** Cài đặt máy: âm lượng nhắc và các việc cần bật trên máy Xiaomi. */
public class SettingsActivity extends Activity {
    private static final int MIN_PERCENT = 10;

    private TextView volumeValue;
    private TextView ttsState;
    private TextToSpeech checker;
    private boolean viAvailable;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        buildUi();
    }

    @Override
    protected void onResume() {
        super.onResume();
        checkVietnamese();
    }

    @Override
    protected void onDestroy() {
        releaseChecker();
        super.onDestroy();
    }

    private void buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Ui.BG);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(Ui.dp(this, 20), Ui.dp(this, 20), Ui.dp(this, 20), Ui.dp(this, 24));
        scroll.addView(root);

        root.addView(Ui.text(this, "Cài đặt máy", 24, Ui.TEXT, true));

        root.addView(Ui.text(this, "Âm lượng nhắc", 14, Ui.GRAY, false),
                Ui.margins(this, 0, 20, 0, 4));
        LinearLayout vol = new LinearLayout(this);
        vol.setOrientation(LinearLayout.HORIZONTAL);
        vol.setGravity(android.view.Gravity.CENTER_VERTICAL);
        SeekBar bar = new SeekBar(this);
        bar.setMax(100 - MIN_PERCENT);
        int current = Math.max(MIN_PERCENT, Math.min(100, Store.volume(this)));
        bar.setProgress(current - MIN_PERCENT);
        volumeValue = Ui.text(this, current + "%", 18, Ui.TEXT, true);
        volumeValue.setMinWidth(Ui.dp(this, 56));
        volumeValue.setGravity(android.view.Gravity.END);
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar s, int p, boolean user) {
                volumeValue.setText((p + MIN_PERCENT) + "%");
            }

            @Override
            public void onStartTrackingTouch(SeekBar s) {
            }

            @Override
            public void onStopTrackingTouch(SeekBar s) {
                Store.setVolume(SettingsActivity.this, s.getProgress() + MIN_PERCENT);
            }
        });
        vol.addView(bar, new LinearLayout.LayoutParams(
                0, Ui.dp(this, 48), 1f));
        vol.addView(volumeValue);
        root.addView(vol);

        Button test = Ui.button(this, "Nghe thử", false);
        test.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Reminder r = new Reminder(-1, 7, 0, "");
                r.repeatCount = 1;
                SpeakService.start(SettingsActivity.this, r);
            }
        });
        root.addView(test, Ui.margins(this, 0, 8, 0, 0));

        root.addView(action("Cho phép tự khởi động", new Runnable() {
            @Override
            public void run() {
                openAutostart();
            }
        }), Ui.margins(this, 0, 28, 0, 0));
        root.addView(action("Bỏ giới hạn pin", new Runnable() {
            @Override
            public void run() {
                openBattery();
            }
        }), Ui.margins(this, 0, 10, 0, 0));
        root.addView(action("Cho phép thông báo", new Runnable() {
            @Override
            public void run() {
                openNotifications();
            }
        }), Ui.margins(this, 0, 10, 0, 0));
        root.addView(action("Cài giọng tiếng Việt", new Runnable() {
            @Override
            public void run() {
                openTtsSettings();
            }
        }), Ui.margins(this, 0, 10, 0, 0));
        ttsState = Ui.text(this, "", 15, Ui.GRAY, false);
        ttsState.setPadding(Ui.dp(this, 4), Ui.dp(this, 6), 0, 0);
        root.addView(ttsState);

        TextView lock = Ui.text(this,
                "Mở màn hình ứng dụng gần đây, nhấn giữ thẻ Nhắc giờ và chọn khoá.",
                15, Ui.TEXT, false);
        root.addView(lock, Ui.margins(this, 4, 24, 4, 0));

        setContentView(scroll);
    }

    private Button action(String label, final Runnable run) {
        Button b = Ui.button(this, label, false);
        b.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                run.run();
            }
        });
        return b;
    }

    // ---------------------------------------------------------------- mở trang hệ thống

    private boolean tryStart(Intent i) {
        try {
            startActivity(i);
            return true;
        } catch (ActivityNotFoundException | SecurityException e) {
            return false;
        } catch (RuntimeException e) {
            return false;
        }
    }

    private void openAppDetails() {
        Intent i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
        i.setData(Uri.fromParts("package", getPackageName(), null));
        if (!tryStart(i)) {
            tryStart(new Intent(Settings.ACTION_SETTINGS));
        }
    }

    private void openAutostart() {
        Intent i = new Intent();
        i.setComponent(new ComponentName("com.miui.securitycenter",
                "com.miui.permcenter.autostart.AutoStartManagementActivity"));
        if (!tryStart(i)) {
            openAppDetails();
        }
    }

    private void openBattery() {
        Intent i = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS);
        i.setData(Uri.parse("package:" + getPackageName()));
        if (!tryStart(i)) {
            openAppDetails();
        }
    }

    private void openNotifications() {
        Intent i = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
        i.putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName());
        if (!tryStart(i)) {
            openAppDetails();
        }
    }

    private void openTtsSettings() {
        Intent settings = new Intent("com.android.settings.TTS_SETTINGS");
        Intent install = new Intent(TextToSpeech.Engine.ACTION_INSTALL_TTS_DATA);
        boolean ok = viAvailable
                ? tryStart(settings) || tryStart(install)
                : tryStart(install) || tryStart(settings);
        if (!ok) {
            if (!tryStart(new Intent(Settings.ACTION_SETTINGS))) {
                Toast.makeText(this, "Mở Cài đặt, tìm Giọng đọc.", Toast.LENGTH_LONG).show();
            }
        }
    }

    // ---------------------------------------------------------------- kiểm tra giọng tiếng Việt

    private void releaseChecker() {
        if (checker != null) {
            try {
                checker.shutdown();
            } catch (RuntimeException e) {
                // bỏ qua
            }
            checker = null;
        }
    }

    private void checkVietnamese() {
        releaseChecker();
        try {
            checker = new TextToSpeech(getApplicationContext(),
                    new TextToSpeech.OnInitListener() {
                        @Override
                        public void onInit(int status) {
                            boolean ok = false;
                            if (status == TextToSpeech.SUCCESS && checker != null) {
                                try {
                                    ok = checker.isLanguageAvailable(new Locale("vi", "VN"))
                                            >= TextToSpeech.LANG_AVAILABLE;
                                } catch (RuntimeException e) {
                                    ok = false;
                                }
                            }
                            viAvailable = ok;
                            ttsState.setText(ok ? "Máy có giọng tiếng Việt."
                                    : "Máy chưa có giọng tiếng Việt.");
                            releaseChecker();
                        }
                    });
        } catch (RuntimeException e) {
            ttsState.setText("Máy chưa có giọng tiếng Việt.");
        }
    }
}
