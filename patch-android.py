# Runs after "npx cap add android": sets the version and release signing.
import os, re, sys
run = os.environ.get('GITHUB_RUN_NUMBER', '1')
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
