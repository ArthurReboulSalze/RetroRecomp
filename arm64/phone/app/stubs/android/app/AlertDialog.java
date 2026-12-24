package android.app;
import android.content.DialogInterface;
public class AlertDialog extends Dialog { public static class Builder {
    public Builder(android.content.Context c, int theme){}
    public Builder setTitle(CharSequence s){return this;} public Builder setMessage(CharSequence s){return this;} public Builder setCancelable(boolean b){return this;}
    public Builder setPositiveButton(CharSequence s, DialogInterface.OnClickListener l){return this;} public Builder setNegativeButton(CharSequence s, DialogInterface.OnClickListener l){return this;}
    public Builder setOnCancelListener(DialogInterface.OnCancelListener l){return this;} public AlertDialog show(){return null;} } }
