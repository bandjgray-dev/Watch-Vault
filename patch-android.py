# Runs after "npx cap add android": sets version + signing, adds the native helpers
# (save-backup-to-file, in-app updater) and the install permission.
import json, os, re, sys

run = os.environ.get('GITHUB_RUN_NUMBER', '1')

# ---------- build.gradle: version + release signing ----------
path = 'android/app/build.gradle'
if not os.path.exists(path):
    sys.exit('Could not find ' + path + ' (the Capacitor template may have changed)')
s = open(path).read()
s, n1 = re.subn(r'versionCode\s*=?\s*\d+', 'versionCode ' + run, s, count=1)
s, n2 = re.subn(r'versionName\s*=?\s*"[^"]*"', 'versionName "1.0.' + run + '"', s, count=1)
block = """lint {
        checkReleaseBuilds false
        abortOnError false
    }
    signingConfigs {
        release {
            storeFile file(System.getenv('KEYSTORE_PATH'))
            storePassword System.getenv('KS_PASS')
            keyAlias System.getenv('KEY_ALIAS')
            keyPassword System.getenv('KS_PASS')
            storeType 'pkcs12'
        }
    }
    buildTypes {
        release {
            signingConfig signingConfigs.release"""
s, n3 = re.subn(r'buildTypes\s*\{\s*release\s*\{', lambda m: block, s, count=1)
if not (n1 and n2 and n3):
    print(s)
    sys.exit('Could not patch build.gradle (versionCode=%d versionName=%d signing=%d)' % (n1, n2, n3))
open(path, 'w').write(s)
print('Patched build.gradle, versionCode', run)

# ---------- AndroidManifest.xml: permission to install the downloaded update ----------
mpath = 'android/app/src/main/AndroidManifest.xml'
if os.path.exists(mpath):
    m = open(mpath).read()
    if 'REQUEST_INSTALL_PACKAGES' not in m:
        m = m.replace('</manifest>', '    <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />\n</manifest>')
        open(mpath, 'w').write(m)
        print('Added REQUEST_INSTALL_PACKAGES')
    m = open(mpath).read()
    if 'android.permission.VIBRATE' not in m:
        m = m.replace('</manifest>', '    <uses-permission android:name="android.permission.VIBRATE" />\n</manifest>')
        open(mpath, 'w').write(m)
        print('Added VIBRATE')
else:
    sys.exit('Could not find ' + mpath)

# ---------- file provider paths (needed to hand the downloaded APK to Android) ----------
xdir = 'android/app/src/main/res/xml'
os.makedirs(xdir, exist_ok=True)
open(xdir + '/file_paths.xml', 'w').write('''<?xml version="1.0" encoding="utf-8"?>
<paths xmlns:android="http://schemas.android.com/apk/res/android">
    <external-path name="my_images" path="." />
    <cache-path name="my_cache_images" path="." />
    <files-path name="my_files" path="." />
</paths>
''')

# ---------- native plugins ----------
app_id = json.load(open('capacitor.config.json'))['appId']
jdir = 'android/app/src/main/java/' + app_id.replace('.', '/')
os.makedirs(jdir, exist_ok=True)

BACKUP = '''package __PKG__;

import android.app.Activity;
import android.content.Intent;
import android.content.ContentResolver;
import android.content.ContentUris;
import android.content.ContentValues;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

@CapacitorPlugin(name = "BackupFile")
public class BackupFilePlugin extends Plugin {
    private static final String PREFS = "backup_file";
    private static final String KEY = "uri";

    private SharedPreferences prefs() {
        return getContext().getSharedPreferences(PREFS, 0);
    }

    private boolean write(Uri uri, String data) {
        try (OutputStream os = getContext().getContentResolver().openOutputStream(uri, "wt")) {
            if (os == null) return false;
            os.write(data.getBytes(StandardCharsets.UTF_8));
            os.flush();
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    @PluginMethod
    public void save(PluginCall call) {
        String data = call.getString("data");
        if (data == null) {
            call.reject("No data");
            return;
        }
        String saved = prefs().getString(KEY, null);
        if (saved != null && write(Uri.parse(saved), data)) {
            JSObject ret = new JSObject();
            ret.put("saved", true);
            ret.put("created", false);
            call.resolve(ret);
            return;
        }
        prefs().edit().remove(KEY).apply();
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("application/json");
        intent.putExtra(Intent.EXTRA_TITLE, call.getString("fileName", "watch-vault-backup.json"));
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(call, intent, "pickResult");
    }

    // Saves (and later overwrites) one file in Documents/WatchVault without opening any picker
    @PluginMethod
    public void saveToDocuments(PluginCall call) {
        String data = call.getString("data");
        String name = call.getString("fileName", "watch-vault-backup.json");
        if (data == null) {
            call.reject("No data");
            return;
        }
        if (Build.VERSION.SDK_INT < 29) {
            call.reject("Not supported on this Android version");
            return;
        }
        try {
            ContentResolver resolver = getContext().getContentResolver();
            Uri collection = MediaStore.Files.getContentUri("external");
            String rel = Environment.DIRECTORY_DOCUMENTS + "/WatchVault";
            Uri target = null;
            Cursor c = resolver.query(collection, new String[] { MediaStore.MediaColumns._ID },
                MediaStore.MediaColumns.DISPLAY_NAME + "=? AND " + MediaStore.MediaColumns.RELATIVE_PATH + "=?",
                new String[] { name, rel + "/" }, null);
            if (c != null) {
                try {
                    if (c.moveToFirst()) target = ContentUris.withAppendedId(collection, c.getLong(0));
                } finally {
                    c.close();
                }
            }
            boolean created = false;
            boolean written = false;
            if (target != null) written = write(target, data);
            if (!written) {
                ContentValues values = new ContentValues();
                values.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
                values.put(MediaStore.MediaColumns.MIME_TYPE, "application/json");
                values.put(MediaStore.MediaColumns.RELATIVE_PATH, rel);
                target = resolver.insert(collection, values);
                created = true;
                written = target != null && write(target, data);
            }
            if (!written) {
                call.reject("Could not write the backup file");
                return;
            }
            JSObject ret = new JSObject();
            ret.put("saved", true);
            ret.put("created", created);
            ret.put("path", rel + "/" + name);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("Could not save the backup: " + e.getMessage());
        }
    }

    @ActivityCallback
    private void pickResult(PluginCall call, ActivityResult result) {
        if (call == null) return;
        JSObject ret = new JSObject();
        if (result.getResultCode() != Activity.RESULT_OK || result.getData() == null || result.getData().getData() == null) {
            ret.put("saved", false);
            call.resolve(ret);
            return;
        }
        Uri uri = result.getData().getData();
        try {
            getContext().getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        } catch (Exception e) {
            // still usable for this session
        }
        String data = call.getString("data");
        if (data != null && write(uri, data)) {
            prefs().edit().putString(KEY, uri.toString()).apply();
            ret.put("saved", true);
            ret.put("created", true);
            call.resolve(ret);
        } else {
            call.reject("Could not write the backup file");
        }
    }

    @PluginMethod
    public void reset(PluginCall call) {
        prefs().edit().remove(KEY).apply();
        call.resolve();
    }
}
'''

UPDATE = '''package __PKG__;

import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import androidx.core.content.FileProvider;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

@CapacitorPlugin(name = "AppUpdate")
public class AppUpdatePlugin extends Plugin {

    @PluginMethod
    public void getVersion(PluginCall call) {
        try {
            PackageInfo pi = getContext().getPackageManager().getPackageInfo(getContext().getPackageName(), 0);
            long code = Build.VERSION.SDK_INT >= 28 ? pi.getLongVersionCode() : pi.versionCode;
            JSObject ret = new JSObject();
            ret.put("versionCode", code);
            ret.put("versionName", pi.versionName);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("Could not read the app version");
        }
    }

    @PluginMethod
    public void install(final PluginCall call) {
        final String url = call.getString("url");
        if (url == null) {
            call.reject("No url");
            return;
        }
        if (Build.VERSION.SDK_INT >= 26 && !getContext().getPackageManager().canRequestPackageInstalls()) {
            Intent s = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getContext().getPackageName()));
            s.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(s);
            JSObject ret = new JSObject();
            ret.put("needsPermission", true);
            call.resolve(ret);
            return;
        }
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    File out = new File(getContext().getCacheDir(), "update.apk");
                    HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                    c.setInstanceFollowRedirects(true);
                    c.setConnectTimeout(15000);
                    c.setReadTimeout(60000);
                    try (InputStream in = c.getInputStream(); FileOutputStream fo = new FileOutputStream(out)) {
                        byte[] buf = new byte[8192];
                        int n;
                        while ((n = in.read(buf)) > 0) {
                            fo.write(buf, 0, n);
                        }
                    } finally {
                        c.disconnect();
                    }
                    Uri uri = FileProvider.getUriForFile(getContext(), getContext().getPackageName() + ".fileprovider", out);
                    Intent i = new Intent(Intent.ACTION_VIEW);
                    i.setDataAndType(uri, "application/vnd.android.package-archive");
                    i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
                    getContext().startActivity(i);
                    JSObject ret = new JSObject();
                    ret.put("started", true);
                    call.resolve(ret);
                } catch (Exception e) {
                    call.reject("Download failed: " + e.getMessage());
                }
            }
        }).start();
    }
}
'''

HAPTIC = '''package __PKG__;

import android.content.Context;
import android.os.Build;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.view.HapticFeedbackConstants;
import android.view.View;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "Haptic")
public class HapticPlugin extends Plugin {

    @SuppressWarnings("deprecation")
    private void fallbackVibrate(int level) {
        try {
            Vibrator v = (Vibrator) getContext().getSystemService(Context.VIBRATOR_SERVICE);
            if (v != null && v.hasVibrator()) {
                if (Build.VERSION.SDK_INT >= 29) {
                    int fx = level >= 3 ? VibrationEffect.EFFECT_HEAVY_CLICK : (level == 2 ? VibrationEffect.EFFECT_CLICK : VibrationEffect.EFFECT_TICK);
                    v.vibrate(VibrationEffect.createPredefined(fx));
                } else if (Build.VERSION.SDK_INT >= 26) {
                    v.vibrate(VibrationEffect.createOneShot(level >= 3 ? 40 : (level == 2 ? 28 : 18), level >= 3 ? 255 : (level == 2 ? 200 : 120)));
                } else {
                    v.vibrate(level >= 3 ? 40 : (level == 2 ? 28 : 18));
                }
            }
        } catch (Exception e) {
            // ignore: haptics are optional
        }
    }

    @PluginMethod
    public void tick(final PluginCall call) {
        final int level = call.getInt("level", 2);
        try {
            final View view = getBridge().getWebView();
            getActivity().runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    boolean ok = false;
                    try {
                        // the same "tick" Android uses for scrolling pickers; works while a finger is on the screen
                        int kind = level >= 3 ? HapticFeedbackConstants.LONG_PRESS : (level == 2 ? HapticFeedbackConstants.VIRTUAL_KEY : HapticFeedbackConstants.CLOCK_TICK);
                        ok = view.performHapticFeedback(kind, HapticFeedbackConstants.FLAG_IGNORE_VIEW_SETTING);
                    } catch (Exception e) {
                        ok = false;
                    }
                    if (!ok) fallbackVibrate(level);
                }
            });
        } catch (Exception e) {
            fallbackVibrate(level);
        }
        call.resolve();
    }
}
'''

MAIN = '''package __PKG__;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(BackupFilePlugin.class);
        registerPlugin(AppUpdatePlugin.class);
        registerPlugin(HapticPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
'''

for name, src in (('BackupFilePlugin', BACKUP), ('AppUpdatePlugin', UPDATE), ('HapticPlugin', HAPTIC), ('MainActivity', MAIN)):
    open(jdir + '/' + name + '.java', 'w').write(src.replace('__PKG__', app_id))
print('Added native plugins in', jdir)
