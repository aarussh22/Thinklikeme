// ============================================================
//  Think Like Me — site settings. Edit ONLY this file.
// ============================================================
window.TLM_CONFIG = {
  // Your real email. Booking requests and challenge sign-ups are sent here.
  // The first time someone submits a form, FormSubmit emails you a one-time
  // "activate" link — click it once and every later request reaches you.
  contactEmail: "",

  // Paste your Calendly event links here once you create them
  // (e.g. "https://calendly.com/yourname/trial-30").
  // While a link is empty, its "Book" button opens the booking form instead.
  calendly: {
    trial: "",
    lesson: "",
    growth: "",
    group: ""
  },

  // Daily Challenge database (Supabase → Project Settings → API).
  // Both values are safe to publish: the database only lets visitors
  // call the challenge functions, never read the answers or emails.
  supabaseUrl: "",
  supabaseAnonKey: "",

  // Prices shown on the "Book a Session" page.
  prices: {
    CAD: { trial: "$15", lesson: "$40", growth: "$145", group: "$60 / month" },
    USD: { trial: "$12", lesson: "$30", growth: "$110", group: "$45 / month" },
    INR: { trial: "₹299", lesson: "₹700", growth: "₹2,500", group: "₹1,500 / month" }
  }
};
