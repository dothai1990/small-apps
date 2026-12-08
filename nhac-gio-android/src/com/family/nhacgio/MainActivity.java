package com.family.nhacgio;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.CompoundButton;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

import java.util.Calendar;
import java.util.List;
import java.util.Locale;

/** Màn hình chính: danh sách lần nhắc. */
public class MainActivity extends Activity {
    private static final String[] LONG_DAYS = {
            "thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật"};

    private LinearLayout list;
    private TextView nextLine;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        buildUi();
        askNotificationOnce();
    }

    @Override
    protected void onResume() {
        super.onResume();
        SpeakService.restoreLeftover(this);
        Scheduler.scheduleAll(this);
        refresh();
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Ui.BG);

        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.VERTICAL);
        head.setPadding(Ui.dp(this, 20), Ui.dp(this, 20), Ui.dp(this, 20), Ui.dp(this, 8));
        head.addView(Ui.text(this, "Nhắc giờ", 28, Ui.TEXT, true));
        nextLine = Ui.text(this, "", 16, Ui.GRAY, false);
        nextLine.setPadding(0, Ui.dp(this, 4), 0, 0);
        head.addView(nextLine);
        root.addView(head);

        ScrollView scroll = new ScrollView(this);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(Ui.dp(this, 12), 0, Ui.dp(this, 12), Ui.dp(this, 12));
        scroll.addView(list);
        root.addView(scroll, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setPadding(Ui.dp(this, 12), Ui.dp(this, 8), Ui.dp(this, 12), Ui.dp(this, 12));
        Button add = Ui.button(this, "Thêm", true);
        add.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                openEdit(-1);
            }
        });
        Button settings = Ui.button(this, "Cài đặt máy", false);
        settings.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                startActivity(new Intent(MainActivity.this, SettingsActivity.class));
            }
        });
        bar.addView(add, Ui.weighted(this, 4));
        bar.addView(settings, Ui.weighted(this, 4));
        root.addView(bar);

        setContentView(root);
    }

    private void openEdit(int id) {
        Intent i = new Intent(this, EditActivity.class);
        i.putExtra("id", id);
        startActivity(i);
    }

    private void refresh() {
        list.removeAllViews();
        List<Reminder> all = Store.load(this);
        for (Reminder r : all) {
            list.addView(row(r), Ui.margins(this, 0, 6, 0, 6));
        }
        updateNextLine();
    }

    private void updateNextLine() {
        long t = Scheduler.nextOverall(this);
        if (t < 0) {
            nextLine.setVisibility(View.GONE);
            return;
        }
        Calendar c = Calendar.getInstance();
        c.setTimeInMillis(t);
        int index = (c.get(Calendar.DAY_OF_WEEK) + 5) % 7;
        nextLine.setText(String.format(Locale.US, "Lần nhắc tới: %02d:%02d %s",
                c.get(Calendar.HOUR_OF_DAY), c.get(Calendar.MINUTE), LONG_DAYS[index]));
        nextLine.setVisibility(View.VISIBLE);
    }

    private View row(final Reminder r) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackground(Ui.rounded(this, Ui.CARD, 16));
        row.setPadding(Ui.dp(this, 16), Ui.dp(this, 14), Ui.dp(this, 12), Ui.dp(this, 14));

        TextView time = Ui.text(this, r.timeLabel(), 28, Ui.TEXT, true);
        time.setMinWidth(Ui.dp(this, 84));
        row.addView(time);

        LinearLayout mid = new LinearLayout(this);
        mid.setOrientation(LinearLayout.VERTICAL);
        String shown = r.text.isEmpty() ? "Chỉ báo giờ" : r.text;
        TextView sentence = Ui.text(this, shown, 16, Ui.TEXT, false);
        sentence.setMaxLines(2);
        sentence.setEllipsize(android.text.TextUtils.TruncateAt.END);
        TextView days = Ui.text(this,
                r.daysLabel() + " · × " + r.repeatCount + " lần", 14, Ui.GRAY, false);
        days.setPadding(0, Ui.dp(this, 2), 0, 0);
        mid.addView(sentence);
        mid.addView(days);
        row.addView(mid, new LinearLayout.LayoutParams(
                0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

        Switch sw = new Switch(this);
        sw.setChecked(r.enabled);
        sw.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(CompoundButton v, boolean on) {
                r.enabled = on;
                Store.put(MainActivity.this, r);
                Scheduler.scheduleAll(MainActivity.this);
                updateNextLine();
            }
        });
        row.addView(sw);

        row.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                openEdit(r.id);
            }
        });
        return row;
    }

    private void askNotificationOnce() {
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED
                && !Store.askedNotif(this)) {
            Store.setAskedNotif(this);
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
    }
}
