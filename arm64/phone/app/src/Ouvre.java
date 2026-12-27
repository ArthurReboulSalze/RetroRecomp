package @PACKAGE@;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.os.Bundle;
import java.util.function.IntConsumer;

/** The icon of the home screen: it starts Retro-Recomp in its Linux folder through Magisk's su, then closes itself. Long press: « Fermer ».
 *  What it has to say is a small window, not a toast: Android hides the toasts of an app without the notification right.
 *  The other program that uses the display, or a conversion in progress, is closed on the player's press only. */
public final class Ouvre extends Activity {
    private static final String FOLDER = "sh /data/local/retro-recomp/";
    private static final int DARK_ALERT = 0x010302d1;       // android.R.style.Theme_DeviceDefault_Dialog_Alert
    private AlertDialog waiting;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (state != null) { finish(); return; }            // brought back by Android, not by a press
        Intent intent = getIntent();
        if (intent != null && "@PACKAGE@.FERME".equals(intent.getAction())) run("etat.sh", this::close);
        else run("joue.sh", this::opened);
    }

    /** One script as root, then what follows from its exit code, on the window's thread. */
    private void run(String script, IntConsumer next) {
        new Thread(() -> {
            int code;
            try { code = new ProcessBuilder("su", "-c", FOLDER + script).redirectErrorStream(true).start().waitFor(); }
            catch (Exception error) { code = -1; }
            final int result = code;
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                if (waiting != null) { waiting.dismiss(); waiting = null; }
                next.accept(result);
            });
        }).start();
    }

    private void opened(int code) {
        if (code == 0) finish();
        else if (code == 3) ask("@OTHER@ est ouvert", "Le fermer et ouvrir Retro-Recomp ?", "Fermer et ouvrir", "Fermeture en cours…", "remplace.sh", this::opened);
        else if (code == 5) say("Fermeture impossible", "@OTHER@ ne s'est pas fermé. Quitte-le depuis son propre menu, puis réessaie.");
        else trouble("Retro-Recomp ne s'est pas ouvert", code);
    }

    /** « Fermer »: the answer of etat.sh (0 closed, 3 open, 4 converting). */
    private void close(int code) {
        if (code == 0) finish();
        else if (code == 3) { hold("Fermeture de Retro-Recomp…"); run("arrete.sh", this::closed); }
        else if (code == 4) ask("Retro-Recomp convertit un jeu", "Le fermer arrête la conversion.", "Fermer", "Fermeture de Retro-Recomp…", "arrete.sh", this::closed);
        else trouble("Retro-Recomp ne s'est pas fermé", code);
    }

    private void closed(int code) {
        if (code == 0) finish(); else trouble("Retro-Recomp ne s'est pas fermé", code);
    }

    private void trouble(String title, int code) {
        // Refused by Magisk. Since 31.1 it asks nothing on screen: the right is given in advance, in its Superuser tab.
        if (code == 13) say("Accès root à accorder", "Magisk > Super-utilisateur > + : active Retro-Recomp, puis réessaie.");
        else if (code == -1) say("Magisk introuvable", "Retro-Recomp a besoin de l'accès root.");
        else say(title, "Code " + code + ".");
    }

    private AlertDialog.Builder box(String title, String text) {
        return new AlertDialog.Builder(this, DARK_ALERT).setTitle(title).setMessage(text).setOnCancelListener(box -> finish());
    }

    private void hold(String text) {
        waiting = new AlertDialog.Builder(this, DARK_ALERT).setMessage(text).setCancelable(false).show();
    }

    private void say(String title, String text) {
        box(title, text).setPositiveButton("OK", (box, which) -> finish()).show();
    }

    private void ask(String title, String text, String yes, String meanwhile, String script, IntConsumer next) {
        box(title, text).setNegativeButton("Annuler", (box, which) -> finish())
            .setPositiveButton(yes, (box, which) -> { hold(meanwhile); run(script, next); }).show();
    }
}
