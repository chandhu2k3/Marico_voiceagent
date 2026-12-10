# Getting a Twilio Number for the Live Test

- **Goal:** obtain a Twilio voice number (DID) that can call our inbound webhook and media bridge.
- **Important:** rules and console labels change. Confirm the current options in your Twilio Console before paying.
- **Companion:** after the number exists, follow `docs/telephony/twilio-live-test.md`.

---

## 1. What you are actually buying

A Twilio phone number is a **DID** — a number that routes calls to Twilio, which then calls your webhook. It is not a SIM and it does not live on your phone.

For this project:

```text
Retailer/test phone dials the Twilio DID
        → Twilio voice webhook
        → our FastAPI backend
        → media WebSocket
        → AI agent speaks
```

You need a number with **Voice** capability. SMS is irrelevant here.

---

## 2. Which number should you buy?

### Recommended for the first live test: a US local number

| Why | Detail |
|---|---|
| Fast | US local numbers do not need a regulatory bundle |
| Voice-capable | Buy a number with the Voice capability |
| Easy to configure | You can set the voice webhook immediately |
| Works from India | You can dial a US number from an Indian mobile, subject to your carrier's international calling |
| Cost | About the price shown in the console; typically a small monthly fee plus per-minute usage |

The caller (you) pays your mobile carrier's international rate. Twilio bills the inbound minutes. For a short test, this is usually a few dollars at most — confirm the live price in the console.

### If you specifically need an Indian number

Twilio's current India position is restrictive:

- Twilio lists **India toll-free (+91 800)** as its India number type. It does **not** list normal Indian local or mobile numbers.
- India toll-free is **inbound only**, reachable **domestically**, and dialled as `000 800 XXX XXXX` (no `+91`, include `000`).
- Twilio's toll-free guidance says the number must be answered outside India, may require ISD activation, and is not for outbound use.
- Outbound calls **from** Indian +91 numbers are blocked by Twilio's Do Not Originate policy. Outbound calls **to** India must originate from international numbers.
- Indian number provisioning can require a regulatory bundle/KYC and review. Timelines vary.

So an Indian Twilio number is a poor fit for a quick two-way prototype test. For production India coverage, an India-licensed provider such as Exotel or Plivo is usually the better carrier. Our registry already accepts those providers, but their media-stream adapters are **not implemented yet**; only the Twilio adapter works today.

### Recommendation

1. **For this live test:** buy a US local Voice number on Twilio.
2. **For production India:** decide separately between Twilio toll-free (inbound only), Exotel or Plivo. Do not block the prototype on an Indian DID.

---

## 3. Create the account

1. Go to `https://www.twilio.com/try-twilio`.
2. Sign up with your email and a strong password.
3. Verify your email.
4. Add your name, company (a personal/prototype name is fine), and your mobile number.
5. Complete the SMS/OTP verification.
6. Answer the onboarding questions. Choose **Programmable Voice** as the product you are exploring.
7. You land in the Twilio Console.

### If you are on a trial

> **The free trial cannot run this media bridge.** Twilio strips the `<Stream>` verb from trial TwiML and replaces it with “The Stream verb is not available on trial accounts.” Trial outbound Calls API requests are also limited to Twilio’s template URLs, not our custom outbound TwiML. You must upgrade to a paid account before the first real call.

A trial is still useful to look around, but it will not work for this project:

| Trial restriction | Impact on this project |
|---|---|
| **`<Stream>` is a blocked TwiML verb** | **The media bridge cannot open; the agent cannot speak or listen** |
| Custom outbound `Url`/`Twiml` is not allowed in the Calls API | **The outbound agent cannot be tested on trial** |
| Inbound calls only from **Verified Caller IDs** | You must verify your mobile before calling the Twilio number |
| A short **trial message** plays before your TwiML | The caller hears a trial preamble |
| **10-minute** maximum call | Fine for a test, not for production |
| Maximum **5 concurrent** calls | Cannot test the 100-call claim |
| One shared trial number; you do not choose it or keep it | Not a stable demo line |
| 30-day expiry | Not a stable demo line |
| Voice limited to sign-up country | May block a US number if you signed up in India |

For this project, **upgrade the account before buying the number**. Upgrading removes the verified-caller restriction and the trial message, unlocks `<Stream>` and custom outbound TwiML, and lets you choose a number.

### What “free” actually means after upgrading

Twilio grants post-upgrade free units, not unlimited free calling:

- **US local number:** first month free.
- **Voice calls:** 75 minutes.
- **Media Streams:** 30 minutes.
- **Text-to-Speech:** 150 units.
- **Speech Recognition:** 150 units.

After those units are used, standard per-minute and per-number charges apply. Check the console’s **Free units tracker** and the current Voice pricing page for your account.

---

## 4. Verify your phone as a caller ID

Do this even on a paid account; it is useful for outbound callback testing later.

1. Console → **Phone Numbers → Manage → Verified Caller IDs**.
2. **Add a new Caller ID**.
3. Enter your mobile in E.164, for example `+91XXXXXXXXXX`.
4. Choose **SMS** verification (trial accounts cannot use call verification).
5. Enter the OTP.
6. Confirm the number shows **Verified**.

On a trial account this step is mandatory before your phone can call the Twilio number.

---

## 5. Buy the number

Console → **Phone Numbers → Manage → Buy a number** (label may be **Search & buy**).

1. **Country:** United States (for the recommended test path).
2. **Capabilities:** tick **Voice**. Leave SMS/MMS unticked unless you need them.
3. Optional filters: choose a number type that is clearly voice-capable.
4. **Search**.
5. Pick a number and click **Buy**.
6. Confirm the monthly price and purchase.

Notes:

- US local numbers normally require no regulatory bundle. Twilio states that regulatory compliance registrations are not required for US numbers (messaging may have separate rules).
- If the console asks for an address or identity check, complete it. Availability and requirements depend on your account and Twilio's current catalog.
- Buy only one number for the first test.

After purchase, the number appears under **Phone Numbers → Manage → Active numbers**.

---

## 6. Prove the number works without our backend

Before touching the tunnel, confirm the number can receive a call.

1. Console → **Develop → TwiML Bins** (or **TwiML Bins** in the current console).
2. Create a bin named `hello-test` with:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Say voice="alice" language="en-IN">Hello. The Twilio number is working.</Say>
</Response>
```

3. Save it.
4. Open **Phone Numbers → Manage → Active numbers → your number**.
5. Under **Voice configuration**, set **A call comes in** to **TwiML Bin** and select `hello-test`.
6. Call the number from your verified mobile.
7. You should hear the message.

If you do not hear it:

- Check the Twilio **Monitor → Logs → Voice** for the call.
- Confirm you dialled the number correctly.
- On trial, confirm your calling phone is a Verified Caller ID.
- Confirm the number has Voice capability.
- Confirm your mobile plan allows international calls (for a US number).

Once this works, the number and inbound route are proven. The rest is our backend.

---

## 7. Collect the values our app needs

| Value | Where to find it | Secret? |
|---|---|---|
| Number in E.164 | Active numbers, e.g. `+1XXXXXXXXXX` | No |
| Account SID | Console Dashboard → Account Info, starts `AC...` | Sensitive |
| Auth Token | Console Dashboard → Account Info | **Yes — never post it in chat** |
| Provider number SID (optional) | Number details, starts `PN...` | No |
| Public host | Your tunnel/deployment, e.g. `abc.trycloudflare.com` | No |

We use the **Account Auth Token** for Twilio webhook signature validation. Do not create an API Key for this and assume it works — the webhook signature is validated with the Auth Token.

---

## 8. Configure the real webhook (after the tunnel exists)

Do not set this before the backend is reachable; Twilio will get an error.

On the number's **Voice configuration**:

| Field | Value |
|---|---|
| A call comes in | **Webhook**, `POST`, `https://<public-host>/api/v1/telephony/twilio/voice` |
| Call status changes | `POST`, `https://<public-host>/api/v1/telephony/twilio/status` |

Then:

1. Start the backend with the matching env values (see `docs/telephony/twilio-live-test.md`).
2. In our admin **Telephony** tab, register the same DID and an agent.
3. Confirm **Live wiring readiness** is green.
4. Run the preflight smoke script.
5. Call the number.

---

## 9. India-specific rules to keep in mind

- Twilio does not sell normal Indian local/mobile numbers; its India catalog is toll-free `+91 800`.
- India toll-free is inbound-only and domestically reachable; international callers cannot reach it.
- Twilio blocks outbound calls **from** +91 numbers.
- Outbound calls **to** India must come from international numbers.
- Commercial calls require recipient consent; unsolicited calls can be treated as UCC under TRAI rules and blocked.
- For an India-first production rollout, evaluate Exotel/Plivo and their DLT/TRAI tooling. That is a carrier decision, not a change to the AI agent.

---

## 10. Cost checklist

- Number rental: shown in the console before purchase.
- Inbound voice minutes: shown on the Twilio Voice pricing page for your number/country.
- Media Streams: Twilio bills Media Streams separately in some plans; check the current Voice pricing add-ons.
- Your mobile carrier's international calling charge when you dial a US number.
- Sarvam STT/LLM/TTS usage for each test call.

Do not rely on stale blog prices. Confirm in the console and the Twilio Voice pricing page for your account.

---

## 11. Final checklist

- [ ] Twilio account created and email/phone verified.
- [ ] Account upgraded or credit added (recommended).
- [ ] Your mobile verified as a Caller ID.
- [ ] Voice-capable number purchased.
- [ ] TwiML Bin test call works.
- [ ] Number in E.164 recorded.
- [ ] Account SID recorded.
- [ ] Auth Token available privately.
- [ ] Tunnel/deployment host chosen.
- [ ] Webhook and status callback URLs ready to paste.
- [ ] Twilio number registered in our Telephony tab.
- [ ] Readiness card green.
- [ ] Preflight smoke passes.
- [ ] Real call placed.

---

## 12. Official references

- Twilio India voice guidelines: `https://www.twilio.com/en-us/guidelines/in/voice`
- Twilio India regulatory guidelines: `https://www.twilio.com/en-us/guidelines/in/regulatory`
- Twilio trial limitations: `https://help.twilio.com/articles/360036052753`
- Twilio verified caller IDs: `https://help.twilio.com/articles/223180048`
- Twilio phone number regulatory FAQ: `https://www.twilio.com/docs/phone-numbers/regulatory/faq`
