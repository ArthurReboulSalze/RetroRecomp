import com.android.apksig.ApkSigner;
import com.android.apksig.ApkVerifier;
import java.io.File;
import java.io.FileInputStream;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.cert.X509Certificate;
import java.util.List;

/** Sign.java <key.p12> <in.apk> <out.apk>: signs the icon with the phone owner's own key (its password in RR_APK_KEY_PASSWORD), then checks the result.
 *  The key never goes in the repository; the same key is needed for every update, or Android refuses it. */
class Sign {
    public static void main(String[] args) throws Exception {
        char[] password = System.getenv("RR_APK_KEY_PASSWORD").toCharArray();
        KeyStore store = KeyStore.getInstance("PKCS12");
        try (FileInputStream file = new FileInputStream(args[0])) { store.load(file, password); }
        String alias = store.aliases().nextElement();
        ApkSigner.SignerConfig signer = new ApkSigner.SignerConfig.Builder("icon", (PrivateKey) store.getKey(alias, password),
            List.of((X509Certificate) store.getCertificate(alias))).build();
        File out = new File(args[2]);
        new ApkSigner.Builder(List.of(signer)).setInputApk(new File(args[1])).setOutputApk(out).setMinSdkVersion(26)
            .setV1SigningEnabled(false).build().sign();
        ApkVerifier.Result result = new ApkVerifier.Builder(out).setMinCheckedPlatformVersion(26).build().verify();
        if (!result.isVerified()) throw new IllegalStateException("the signature does not verify: " + result.getErrors());
        StringBuilder who = new StringBuilder();
        for (byte b : java.security.MessageDigest.getInstance("SHA-256").digest(store.getCertificate(alias).getEncoded())) who.append(String.format("%02x", b));
        System.out.println("signed, verified; certificate sha256 " + who);
    }
}
