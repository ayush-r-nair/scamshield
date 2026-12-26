import json
from pathlib import Path

from backend.app.engines.categories import REVISION, VERSION, default_matcher

CASES = [
    ("bank_kyc", "Your KYC is overdue. Submit identity proof to keep your bank account open."),
    ("bank_kyc", "Bank customer verification expires tonight. Renew your identity documents."),
    ("payment", "Scan this UPI QR code to collect your refund."),
    ("payment", "Accept the payment request in your wallet to get your money back."),
    ("recruitment", "A recruiter wants a deposit before my job interview."),
    ("recruitment", "Your job application succeeded. Transfer a joining fee before your first day."),
    ("courier", "Your parcel is delayed. Pay the courier to arrange redelivery."),
    ("courier", "Shipment on hold. Settle a small postage charge to release the package."),
    ("investment", "Double your capital in five days with guaranteed investment returns."),
    ("investment", "Our trading plan promises risk free profits of 30 percent every week."),
    ("rewards", "You won the lottery. Pay the prize processing charge."),
    ("rewards", "Congratulations, you are our lucky winner. Claim your gift voucher today."),
    ("authority", "The police have issued a digital arrest order. Stay on this call."),
    ("authority", "This is customs. Keep this investigation secret or face arrest."),
    ("account", "Forward the one time passcode to unlock your account."),
    ("account", "Tell me the verification code that was just sent to your phone."),
    ("phishing", "Follow this sign in link and enter your login details."),
    ("phishing", "Confirm your username and credentials through the form below."),
    ("unknown", "Never share your OTP with someone who calls you."),
    ("unknown", "Your dentist appointment is confirmed for Tuesday."),
    ("unknown", "Bring the books to class tomorrow."),
    ("unknown", "The delivery driver and the recruiter are both waiting."),
]

def evaluate():
    matcher = default_matcher()
    if matcher.encoder is None:
        raise RuntimeError("Verified local encoder required")
    rows = []
    for expected, text in CASES:
        result = matcher.match(text, False)
        if result.semantic_status != "available":
            raise RuntimeError("Local encoding failed")
        rows.append(dict(expected=expected, predicted=result.name,
                         similarity=result.similarity, margin=result.margin))
    return dict(synthetic=True, profiles=VERSION, revision=REVISION, rows=rows,
                correct=sum(r["expected"] == r["predicted"] for r in rows),
                abstained=sum(r["predicted"] == "unknown" for r in rows))

if __name__ == "__main__":
    result = evaluate()
    Path("artifacts/metrics/categories_synthetic.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
    print(result["correct"], "matches out of", len(CASES), "unknown", result["abstained"])
