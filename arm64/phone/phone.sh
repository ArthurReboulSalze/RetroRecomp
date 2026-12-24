# phone.sh: read by the scripts that speak to the phone (Git Bash or Linux). RR_PHONE (user@address, in local.sh) is its Termux SSH server, by key only.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"
: "${RR_PHONE:?user@address of the phone: write it in arm64/local.sh}"; PORT=${RR_PHONE_PORT:-8022}; INBOX=rr-arrivee      # RR_PHONE_SSH: more ssh options
phone() { ssh $RR_PHONE_SSH -o BatchMode=yes -o ConnectTimeout=10 -p $PORT "$RR_PHONE" "$@"; }
send() { scp -q -O $RR_PHONE_SSH -o BatchMode=yes -o ConnectTimeout=10 -P $PORT "$@" "$RR_PHONE:$INBOX/"; }                  # files into the phone's inbox
fetch() { scp -q -O $RR_PHONE_SSH -o BatchMode=yes -o ConnectTimeout=10 -P $PORT "$RR_PHONE:$INBOX/$1" "$2"; }
screen_on() { phone 'su -c "dumpsys power"' | grep -q 'mWakefulness=Awake'; }
