package com.family.nhacgio;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.TimePickerDialog;
import android.content.DialogInterface;
import android.content.pm.PackageManager;
import android.media.MediaPlayer;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.TimePicker;
import android.widget.Toast;

import java.io.File;

/** Thêm hoặc sửa một lần nhắc. */
public class EditActivity extends Activity {
    private static final int REQ_RECORD = 10;

    private Reminder r;
    private boolean isNew;
    private boolean saved;

    private Button timeBtn;
    private EditText textEt;
    private EditText gapEt;
    private EditText repeatEt;
    private TextView[] chips = new TextView[7];
    private RadioButton ttsRadio;
    private RadioButton voiceRadio;
    private LinearLayout voiceBox;
    private Button recBtn;
    private Button replayBtn;
    private Button delRecBtn;
    private TextView recState;

    private MediaRecorder recorder;
    private MediaPlayer player;
    private boolean recording;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        int id = getIntent().getIntExtra("id", -1);
        Reminder found = id >= 0 ? Store.get(this, id) : null;
        if (found == null) {
            r = new Reminder();
            r.id = Store.newId(this);
            isNew = true;
        } else {
            r = found.copy();
        }
        buildUi();
        fill();
    }

    @Override
    protected void onStop() {
        stopRecord();
        stopPlayer();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        if (!saved && Store.get(this, r.id) == null) {
            Reminder.recFile(this, r.id).delete();
        }
        super.onDestroy();
    }

    // ---------------------------------------------------------------- giao diện

    private void buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(Ui.dp(this, 20), Ui.dp(this, 20), Ui.dp(this, 20), Ui.dp(this, 24));
        scroll.addView(root);

        root.addView(Ui.text(this, isNew ? "Thêm lần nhắc" : "Sửa lần nhắc", 24, Ui.TEXT, true));

        root.addView(label("Giờ"), Ui.margins(this, 0, 20, 0, 4));
        timeBtn = Ui.button(this, "", false);
        timeBtn.setTextSize(30);
        timeBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                pickTime();
            }
        });
        root.addView(timeBtn, Ui.margins(this, 0, 0, 0, 0));

        root.addView(label("Câu nhắc"), Ui.margins(this, 0, 20, 0, 4));
        textEt = new EditText(this);
        textEt.setTextSize(18);
        textEt.setInputType(InputType.TYPE_CLASS_TEXT
                | InputType.TYPE_TEXT_FLAG_MULTI_LINE
                | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        textEt.setMinLines(2);
        textEt.setHint("Để trống thì chỉ báo giờ");
        textEt.setGravity(Gravity.TOP);
        textEt.setBackground(Ui.rounded(this, Ui.CARD, 12));
        textEt.setPadding(Ui.dp(this, 14), Ui.dp(this, 12), Ui.dp(this, 14), Ui.dp(this, 12));
        root.addView(textEt, Ui.margins(this, 0, 0, 0, 0));

        root.addView(label("Ngày"), Ui.margins(this, 0, 20, 0, 4));
        LinearLayout days = new LinearLayout(this);
        days.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < 7; i++) {
            final int index = i;
            TextView chip = Ui.text(this, Reminder.shortDay(i), 15, Ui.TEXT, true);
            chip.setGravity(Gravity.CENTER);
            chip.setMinHeight(Ui.dp(this, 44));
            chip.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    r.daysMask ^= (1 << index);
                    paintChips();
                }
            });
            chips[i] = chip;
            days.addView(chip, Ui.weighted(this, 2));
        }
        root.addView(days);

        root.addView(label("Giọng đọc"), Ui.margins(this, 0, 20, 0, 4));
        RadioGroup group = new RadioGroup(this);
        group.setOrientation(LinearLayout.HORIZONTAL);
        ttsRadio = radio("Giọng máy");
        voiceRadio = radio("Giọng mình");
        group.addView(ttsRadio);
        group.addView(voiceRadio);
        group.setOnCheckedChangeListener(new RadioGroup.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(RadioGroup g, int checkedId) {
                r.source = voiceRadio.isChecked() ? Reminder.VOICE : Reminder.TTS;
                updateVoiceUi();
            }
        });
        root.addView(group);

        voiceBox = new LinearLayout(this);
        voiceBox.setOrientation(LinearLayout.VERTICAL);
        LinearLayout voiceRow = new LinearLayout(this);
        voiceRow.setOrientation(LinearLayout.HORIZONTAL);
        recBtn = Ui.button(this, "Ghi âm", true);
        recBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (recording) {
                    stopRecord();
                } else {
                    startRecord();
                }
            }
        });
        replayBtn = Ui.button(this, "Nghe lại", false);
        replayBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                replay();
            }
        });
        voiceRow.addView(recBtn, Ui.weighted(this, 2));
        voiceRow.addView(replayBtn, Ui.weighted(this, 2));
        voiceBox.addView(voiceRow, Ui.margins(this, 0, 8, 0, 0));
        delRecBtn = Ui.button(this, "Xoá bản thu", false);
        delRecBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                stopPlayer();
                Reminder.recFile(EditActivity.this, r.id).delete();
                updateVoiceUi();
            }
        });
        voiceBox.addView(delRecBtn, Ui.margins(this, 2, 8, 2, 0));
        recState = Ui.text(this, "", 15, Ui.GRAY, false);
        recState.setPadding(Ui.dp(this, 2), Ui.dp(this, 6), 0, 0);
        voiceBox.addView(recState);
        root.addView(voiceBox);

        LinearLayout opts = new LinearLayout(this);
        opts.setOrientation(LinearLayout.HORIZONTAL);
        opts.setGravity(Gravity.CENTER_VERTICAL);

        LinearLayout repeatCol = new LinearLayout(this);
        repeatCol.setOrientation(LinearLayout.VERTICAL);
        repeatCol.addView(label("Số lần đọc"));
        repeatEt = new EditText(this);
        repeatEt.setInputType(InputType.TYPE_CLASS_NUMBER);
        repeatEt.setTextSize(18);
        repeatEt.setMaxLines(1);
        repeatCol.addView(repeatEt);
        opts.addView(repeatCol, Ui.weighted(this, 2));

        LinearLayout gapCol = new LinearLayout(this);
        gapCol.setOrientation(LinearLayout.VERTICAL);
        gapCol.addView(label("Cách nhau (giây)"));
        gapEt = new EditText(this);
        gapEt.setInputType(InputType.TYPE_CLASS_NUMBER);
        gapEt.setTextSize(18);
        gapEt.setMaxLines(1);
        gapCol.addView(gapEt);
        opts.addView(gapCol, Ui.weighted(this, 2));
        root.addView(opts, Ui.margins(this, 0, 20, 0, 0));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        Button save = Ui.button(this, "Lưu", true);
        save.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                save();
            }
        });
        Button test = Ui.button(this, "Nghe thử", false);
        test.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                testPlay();
            }
        });
        bar.addView(save, Ui.weighted(this, 2));
        bar.addView(test, Ui.weighted(this, 2));
        if (!isNew) {
            Button del = Ui.button(this, "Xoá", false);
            del.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    confirmDelete();
                }
            });
            bar.addView(del, Ui.weighted(this, 2));
        }
        root.addView(bar, Ui.margins(this, 0, 28, 0, 0));

        scroll.setBackgroundColor(Ui.BG);
        setContentView(scroll);
    }

    private TextView label(String s) {
        return Ui.text(this, s, 14, Ui.GRAY, false);
    }

    private RadioButton radio(String s) {
        RadioButton rb = new RadioButton(this);
        rb.setText(s);
        rb.setTextSize(17);
        rb.setTextColor(Ui.TEXT);
        rb.setPadding(Ui.dp(this, 4), Ui.dp(this, 8), Ui.dp(this, 20), Ui.dp(this, 8));
        return rb;
    }

    private void fill() {
        textEt.setText(r.text);
        gapEt.setText(String.valueOf(r.gapSeconds));
        repeatEt.setText(String.valueOf(r.repeatCount));
        if (r.isVoice()) {
            voiceRadio.setChecked(true);
        } else {
            ttsRadio.setChecked(true);
        }
        showTime();
        paintChips();
        updateVoiceUi();
    }

    private void showTime() {
        timeBtn.setText(r.timeLabel());
    }

    private void paintChips() {
        for (int i = 0; i < 7; i++) {
            boolean on = r.hasDay(i);
            chips[i].setBackground(Ui.rounded(this, on ? Ui.PRIMARY : Ui.SOFT, 10));
            chips[i].setTextColor(on ? 0xFFFFFFFF : Ui.TEXT);
        }
    }

    private void pickTime() {
        new TimePickerDialog(this, new TimePickerDialog.OnTimeSetListener() {
            @Override
            public void onTimeSet(TimePicker view, int hour, int minute) {
                r.hour = hour;
                r.minute = minute;
                showTime();
            }
        }, r.hour, r.minute, true).show();
    }

    private void updateVoiceUi() {
        boolean voice = r.isVoice();
        voiceBox.setVisibility(voice ? View.VISIBLE : View.GONE);
        boolean has = Reminder.hasRecording(this, r.id);
        recBtn.setText(recording ? "Dừng" : "Ghi âm");
        Ui.enable(replayBtn, has && !recording);
        Ui.enable(delRecBtn, has && !recording);
        recState.setText(recording ? "Đang ghi…" : "");
    }

    // ---------------------------------------------------------------- lưu, xoá, nghe thử

    private boolean readFields() {
        // Câu nhắc có thể để trống: khi đó chỉ báo giờ.
        String text = textEt.getText().toString().trim();
        if (r.daysMask == 0) {
            toast("Chọn ngày nhắc.");
            return false;
        }
        if (r.isVoice() && !Reminder.hasRecording(this, r.id)) {
            toast("Ghi âm câu nhắc.");
            return false;
        }
        int times;
        try {
            times = Integer.parseInt(repeatEt.getText().toString().trim());
        } catch (NumberFormatException e) {
            times = 0;
        }
        if (times < 1 || times > Reminder.MAX_REPEAT) {
            toast("Số lần đọc từ 1 đến " + Reminder.MAX_REPEAT + ".");
            return false;
        }
        r.repeatCount = times;
        int gap = 10;
        try {
            gap = Integer.parseInt(gapEt.getText().toString().trim());
        } catch (NumberFormatException e) {
            // để mặc định
        }
        r.text = text;
        r.gapSeconds = Math.max(1, Math.min(60, gap));
        return true;
    }

    private void save() {
        stopRecord();
        if (!readFields()) {
            return;
        }
        Store.put(this, r);
        Scheduler.scheduleAll(this);
        saved = true;
        finish();
    }

    private void testPlay() {
        stopRecord();
        stopPlayer();
        if (!readFields()) {
            return;
        }
        SpeakService.start(this, r);
    }

    private void confirmDelete() {
        new AlertDialog.Builder(this)
                .setMessage("Xoá lần nhắc này?")
                .setPositiveButton("Xoá", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int which) {
                        Store.delete(EditActivity.this, r.id);
                        Scheduler.cancel(EditActivity.this, r.id);
                        Scheduler.scheduleAll(EditActivity.this);
                        saved = true;
                        finish();
                    }
                })
                .setNegativeButton("Thôi", null)
                .show();
    }

    // ---------------------------------------------------------------- ghi âm

    private void startRecord() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_RECORD);
            return;
        }
        stopPlayer();
        File f = Reminder.recFile(this, r.id);
        try {
            MediaRecorder m = Build.VERSION.SDK_INT >= 31
                    ? new MediaRecorder(this) : new MediaRecorder();
            m.setAudioSource(MediaRecorder.AudioSource.MIC);
            m.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            m.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
            m.setAudioEncodingBitRate(64000);
            m.setAudioSamplingRate(44100);
            m.setMaxDuration(30000);
            m.setOutputFile(f.getAbsolutePath());
            m.setOnInfoListener(new MediaRecorder.OnInfoListener() {
                @Override
                public void onInfo(MediaRecorder mr, int what, int extra) {
                    if (what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_DURATION_REACHED) {
                        stopRecord();
                    }
                }
            });
            m.prepare();
            m.start();
            recorder = m;
            recording = true;
        } catch (Exception e) {
            releaseRecorder();
            f.delete();
            toast("Ghi âm lại.");
        }
        updateVoiceUi();
    }

    private void stopRecord() {
        if (recorder == null) {
            return;
        }
        try {
            recorder.stop();
        } catch (RuntimeException e) {
            Reminder.recFile(this, r.id).delete();
            toast("Ghi âm lại.");
        }
        releaseRecorder();
        updateVoiceUi();
    }

    private void releaseRecorder() {
        if (recorder != null) {
            try {
                recorder.release();
            } catch (RuntimeException e) {
                // bỏ qua
            }
            recorder = null;
        }
        recording = false;
    }

    private void replay() {
        stopPlayer();
        try {
            MediaPlayer m = new MediaPlayer();
            player = m;
            // Alarm stream so playback is audible even when media volume is 0
            m.setAudioAttributes(new android.media.AudioAttributes.Builder()
                    .setUsage(android.media.AudioAttributes.USAGE_ALARM)
                    .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build());
            m.setDataSource(Reminder.recFile(this, r.id).getAbsolutePath());
            m.setOnCompletionListener(new MediaPlayer.OnCompletionListener() {
                @Override
                public void onCompletion(MediaPlayer p) {
                    stopPlayer();
                }
            });
            m.prepare();
            m.start();
        } catch (Exception e) {
            stopPlayer();
            toast("Ghi âm lại.");
        }
    }

    private void stopPlayer() {
        if (player != null) {
            try {
                player.release();
            } catch (RuntimeException e) {
                // bỏ qua
            }
            player = null;
        }
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        if (code == REQ_RECORD) {
            if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) {
                startRecord();
            } else {
                toast("Cho phép dùng micro để ghi âm.");
            }
        }
    }

    private void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_SHORT).show();
    }
}
