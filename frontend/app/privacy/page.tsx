import type { Metadata } from "next";
import { CONTACT_EMAIL, LEGAL_UPDATED, OPERATOR_NAME, SITE_NAME } from "@/lib/site";

export const metadata: Metadata = { title: `Privacy Policy — ${SITE_NAME}` };

const sections: { title: string; body: string[] }[] = [
  {
    title: "What we collect",
    body: [
      "Account data: your email address, display name and a salted hash of your password (we never store the password itself), plus when you accepted these terms.",
      "Content: the characters you create, your conversations and the memory summaries generated from them, and your favorites.",
      "Technical data: session cookies, a security (CSRF) cookie, and server logs containing request path, status, timing and IP address, used for security and troubleshooting. Display preferences (theme, density) are stored only in your browser.",
    ],
  },
  {
    title: "How we use it",
    body: [
      "To run the service: sign you in, store your chats, generate replies and keep conversation memory. To keep it safe: rate limiting, abuse prevention and debugging. We do not sell your data and we do not use advertising trackers.",
    ],
  },
  {
    title: "Who receives it",
    body: [
      "Your messages, the character definition and the conversation summary are sent to our AI provider (OpenAI) to produce replies, under that provider's own data terms. Our hosting and database providers process data on our behalf. We disclose data when required by law.",
    ],
  },
  {
    title: "Retention and your rights",
    body: [
      "We keep your data while your account exists. In Settings you can export a copy of your data and permanently delete your account; deletion removes your conversations, favorites and private characters. Characters you published publicly are kept but detached from your account. Server logs are retained for a limited period for security.",
      `Depending on where you live you may have further rights (access, correction, objection, complaint to a regulator). Contact ${CONTACT_EMAIL}.`,
    ],
  },
  {
    title: "Cookies",
    body: [
      "We use two strictly necessary cookies: one keeps you signed in, the other protects against cross-site request forgery. We do not use analytics or advertising cookies.",
    ],
  },
  {
    title: "Contact",
    body: [`${OPERATOR_NAME} — ${CONTACT_EMAIL}.`],
  },
];

export default function PrivacyPage() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-10 sm:px-8">
      <h1 className="font-editorial text-4xl">Privacy Policy</h1>
      <p className="mt-1.5 text-xs text-[var(--text-subtle)]">Last updated {LEGAL_UPDATED}</p>
      <div className="mt-8 space-y-7">
        {sections.map((s) => (
          <section key={s.title}>
            <h2 className="text-lg font-semibold">{s.title}</h2>
            {s.body.map((p) => (
              <p key={p} className="mt-2 text-sm leading-7 text-[var(--text-muted)]">
                {p}
              </p>
            ))}
          </section>
        ))}
      </div>
    </main>
  );
}
