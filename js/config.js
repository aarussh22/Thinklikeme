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
  supabaseUrl: "https://xcjzplljvypejpymhwzb.supabase.co",
  supabaseAnonKey: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InhjanpwbGxqdnlwZWpweW1od3piIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTgzOTEyNjMsImV4cCI6MjExMzk2NzI2M30.EF827McVdRta3rgdX8oSe69cCrpCKauieCJcjkSBcgE",

  // Prices shown on the "Book a Session" page. The trial price is shown
  // crossed out, with "FREE" next to it.
  prices: {
    CAD: { trial: "$15", lesson: "$25", growth: "$95", group: "$80 / month" },
    USD: { trial: "$12", lesson: "$18", growth: "$70", group: "$60 / month" },
    INR: { trial: "₹299", lesson: "₹500", growth: "₹1,800", group: "₹2,000 / month" }
  }
};
