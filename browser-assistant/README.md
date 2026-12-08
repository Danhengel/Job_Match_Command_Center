# CareerNavIQ browser assistant (experimental)

This optional Chrome/Edge Manifest V3 extension is a candidate-side helper for hosted Greenhouse and Lever job forms. It uses only activeTab and scripting permissions; no background service, remote endpoint, storage, or employer credentials. It does not submit applications or solve login or CAPTCHA challenges.

Install for local testing: download or clone this branch, open chrome://extensions (or edge://extensions), enable Developer mode, choose Load unpacked, and select the browser-assistant directory. Do not install an unreviewed copy. Open the job's hosted form, click the extension, enter verified contact details, optionally select the exact tailored PDF downloaded from CareerNavIQ, confirm the displayed destination, and click Fill selected fields. Review everything on the employer page before submitting. A file selection can trigger an employer-side upload immediately. Existing values and unmatched or ambiguous labels are left alone.

This is a prototype, not a published store extension or a guaranteed ATS integration. Embedded forms, dynamic labels, custom controls, nonstandard forms and other ATS platforms may require manual completion. Test with nonpersonal sample data on a controlled fixture before using it with real applicant data. Never treat a field fill or file selection as a submission confirmation.
