const api = "/api/v1";
const jobsById = new Map();
const statusMessage = document.querySelector("#status-message");

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined && text !== null) element.textContent = String(text);
  if (className) element.className = className;
  return element;
}

function showMessage(message, kind = "success") {
  statusMessage.textContent = message;
  statusMessage.dataset.kind = kind;
  statusMessage.hidden = false;
  statusMessage.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function request(path, options = {}) {
  const headers = { ...options.headers };
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(`${api}${path}`, {
    ...options,
    headers,
  });
  const contentType = response.headers.get("content-type") || "";
  const result = contentType.includes("application/json")
    ? await response.json()
    : await response.text();
  if (!response.ok) {
    const detail = typeof result === "object" && result !== null
      ? result.detail || JSON.stringify(result)
      : result;
    throw new Error(detail || `Request failed (${response.status}).`);
  }
  return result;
}

function formValues(form) {
  return Object.fromEntries(new FormData(form).entries());
}

function renderEmpty(container, message) {
  container.replaceChildren(node("p", message, "empty-state"));
}

async function loadFacts() {
  const container = document.querySelector("#facts-list");
  const facts = await request("/profile/facts");
  container.replaceChildren();
  if (!facts.length) return renderEmpty(container, "No profile facts yet. Add one with its source and evidence.");

  for (const fact of facts) {
    const card = node("article", undefined, "item-card");
    const heading = node("h4", fact.value);
    const category = node("p", `${fact.category} · Source: ${fact.source}`);
    const badge = node(
      "span",
      fact.verified ? "Confirmed" : "Needs your confirmation",
      `fact-status ${fact.verified ? "verified" : "unverified"}`,
    );
    const evidence = node("p", fact.evidence, "evidence");
    card.append(heading, category, badge, evidence);
    if (!fact.verified) {
      const actions = node("div", undefined, "card-actions");
      const confirm = node("button", "I confirm this fact");
      confirm.type = "button";
      confirm.addEventListener("click", async () => {
        await withAction(confirm, async () => {
          await request(`/profile/facts/${encodeURIComponent(fact.id)}/confirm`, {
            method: "POST",
            body: JSON.stringify({ confirmed: true }),
          });
          await loadFacts();
          showMessage("Profile fact confirmed.");
        });
      });
      actions.append(confirm);
      card.append(actions);
    }
    container.append(card);
  }
}

async function loadResumeCandidates() {
  const container = document.querySelector("#resume-candidates");
  const candidates = await request("/resume-candidates?status=pending");
  container.replaceChildren();
  if (!candidates.length) {
    return renderEmpty(container, "No resume suggestions waiting for review.");
  }

  for (const candidate of candidates) {
    const card = node("article", undefined, "item-card");
    const title = node("h4", `From ${candidate.resume_filename}`);
    const categoryLabel = node("label", "Category");
    const category = document.createElement("select");
    for (const [value, label] of [
      ["skill", "Skill"],
      ["experience", "Experience"],
      ["education", "Education"],
      ["project", "Project"],
      ["achievement", "Achievement"],
      ["preference", "Preference"],
    ]) {
      category.append(new Option(label, value, false, value === candidate.category));
    }
    categoryLabel.append(category);
    const valueLabel = node("label", "Fact to add");
    const value = document.createElement("input");
    value.maxLength = 2000;
    value.value = candidate.value;
    value.required = true;
    valueLabel.append(value);
    const evidenceLabel = node("label", "Supporting resume text");
    const evidence = document.createElement("textarea");
    evidence.rows = 3;
    evidence.maxLength = 5000;
    evidence.value = candidate.evidence;
    evidence.required = true;
    evidenceLabel.append(evidence);

    const actions = node("div", undefined, "card-actions");
    const save = node("button", "Save edits", "button-secondary");
    save.type = "button";
    save.addEventListener("click", async () => {
      await withAction(save, async () => {
        await request(`/resume-candidates/${encodeURIComponent(candidate.id)}`, {
          method: "PATCH",
          body: JSON.stringify({
            category: category.value,
            value: value.value,
            evidence: evidence.value,
          }),
        });
        await loadResumeCandidates();
        showMessage("Suggestion updated. Review it before confirming.");
      });
    });
    const confirm = node("button", "Confirm fact");
    confirm.type = "button";
    confirm.addEventListener("click", async () => {
      if (!value.value.trim() || !evidence.value.trim()) {
        showMessage("A fact and its supporting evidence are both required.", "error");
        return;
      }
      await withAction(confirm, async () => {
        if (
          value.value !== candidate.value ||
          evidence.value !== candidate.evidence ||
          category.value !== candidate.category
        ) {
          await request(`/resume-candidates/${encodeURIComponent(candidate.id)}`, {
            method: "PATCH",
            body: JSON.stringify({
              category: category.value,
              value: value.value,
              evidence: evidence.value,
            }),
          });
        }
        await request(`/resume-candidates/${encodeURIComponent(candidate.id)}/confirm`, {
          method: "POST",
          body: JSON.stringify({ explicit_confirmation: true }),
        });
        await Promise.all([loadResumeCandidates(), loadFacts()]);
        showMessage("Fact confirmed and added to your verified profile.");
      });
    });
    const reject = node("button", "Discard suggestion", "button-secondary");
    reject.type = "button";
    reject.addEventListener("click", async () => {
      await withAction(reject, async () => {
        await request(`/resume-candidates/${encodeURIComponent(candidate.id)}/reject`, {
          method: "POST",
          body: JSON.stringify({ explicit_confirmation: true }),
        });
        await loadResumeCandidates();
        showMessage("Resume suggestion discarded.");
      });
    });
    actions.append(save, confirm, reject);
    card.append(title, categoryLabel, valueLabel, evidenceLabel, actions);
    container.append(card);
  }
}

async function loadJobs() {
  const container = document.querySelector("#jobs-list");
  const jobs = await request("/jobs");
  jobsById.clear();
  for (const job of jobs) jobsById.set(job.id, job);
  container.replaceChildren();
  if (!jobs.length) return renderEmpty(container, "No saved jobs yet. Add a role to see how it matches.");

  for (const job of jobs) {
    const card = node("article", undefined, "item-card");
    const heading = node("h4", `${job.title} · ${job.company}`);
    const details = node(
      "p",
      `${job.location}${job.country ? ` · ${job.country}` : ""}${job.remote ? " · Remote" : ""}`,
    );
    const link = node("a", "View original posting");
    link.href = job.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const requirements = node(
      "p",
      job.required_skills.length
        ? `Requirements: ${job.required_skills.join(", ")}`
        : "No required skills listed.",
    );
    const actions = node("div", undefined, "card-actions");
    const matchButton = node("button", "Check match");
    matchButton.type = "button";
    const result = node("div", undefined, "match-result");
    result.hidden = true;
    matchButton.addEventListener("click", async () => {
      await withAction(matchButton, async () => {
        const match = await request(`/jobs/${encodeURIComponent(job.id)}/match`);
        renderMatch(result, match);
        result.hidden = false;
      });
    });
    const saveButton = node("button", "Track application", "button-secondary");
    saveButton.type = "button";
    saveButton.addEventListener("click", async () => {
      await withAction(saveButton, async () => {
        await request("/applications", {
          method: "POST",
          body: JSON.stringify({ job_id: job.id }),
        });
        await loadApplications();
        showMessage(`Application tracker created for ${job.company}.`);
        document.querySelector("#applications").scrollIntoView({ behavior: "smooth" });
      });
    });
    actions.append(matchButton, saveButton);
    card.append(heading, details, link, requirements, actions, result);
    container.append(card);
  }
}

function renderMatch(container, match) {
  container.replaceChildren();
  const score = match.score === null ? "Not scored" : `${match.score}% skill coverage`;
  container.append(node("strong", score));
  if (match.reasons?.length) {
    for (const reason of match.reasons) container.append(node("p", reason));
  }
  if (match.evidence?.length) {
    container.append(node("p", "Evidence from your confirmed profile:"));
    for (const item of match.evidence) {
      container.append(node("p", `${item.required_skill}: “${item.excerpt}” · ${item.source}`));
    }
  }
}

async function loadApplications() {
  const container = document.querySelector("#applications-list");
  const applications = await request("/applications");
  container.replaceChildren();
  if (!applications.length) {
    return renderEmpty(container, "No applications being tracked. Save a job to get started.");
  }

  for (const application of applications) {
    container.append(await renderApplication(application));
  }
}

async function renderApplication(application) {
  const job = jobsById.get(application.job_id);
  const card = node("article", undefined, "application-card");
  const header = node("div", undefined, "application-topline");
  const titleGroup = node("div");
  titleGroup.append(
    node("h4", job ? `${job.title} · ${job.company}` : "Saved application"),
    node("p", job ? job.location : application.job_id),
  );
  header.append(titleGroup, node("span", application.status.replaceAll("_", " "), "status-chip"));
  card.append(header);

  const editor = node("div", undefined, "application-editor");
  const coverLabel = node("label", "Cover letter / application response");
  const cover = node("textarea");
  cover.rows = 5;
  cover.maxLength = 20000;
  cover.value = typeof application.draft_payload.cover_letter === "string"
    ? application.draft_payload.cover_letter
    : "";
  coverLabel.append(cover);
  const resumeLabel = node("label", "Resume version or notes");
  const resume = node("textarea");
  resume.rows = 3;
  resume.maxLength = 10000;
  resume.value = typeof application.draft_payload.resume_version === "string"
    ? application.draft_payload.resume_version
    : "";
  resumeLabel.append(resume);
  editor.append(coverLabel, resumeLabel);

  const saveButton = node("button", "Save draft");
  saveButton.type = "button";
  saveButton.addEventListener("click", async () => {
    await withAction(saveButton, async () => {
      await request(`/applications/${encodeURIComponent(application.id)}/draft`, {
        method: "PUT",
        body: JSON.stringify({
          payload: {
            cover_letter: cover.value,
            resume_version: resume.value,
          },
        }),
      });
      await loadApplications();
      showMessage("Draft saved. Any previous approval has been cleared.");
    });
  });
  editor.append(saveButton);

  if (application.status === "ready_for_review") {
    const approvalLabel = node("label", undefined, "approval-check");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    const approvalText = node(
      "span",
      `I reviewed this exact draft and explicitly approve it. Digest: ${application.draft_digest}`,
    );
    approvalLabel.append(checkbox, approvalText);
    const approveButton = node("button", "Approve this exact draft");
    approveButton.type = "button";
    approveButton.addEventListener("click", async () => {
      if (!checkbox.checked) {
        showMessage("Review the draft and check the approval box before approving.", "error");
        return;
      }
      await withAction(approveButton, async () => {
        await request(`/applications/${encodeURIComponent(application.id)}/approve`, {
          method: "POST",
          body: JSON.stringify({
            explicit_confirmation: true,
            expected_digest: application.draft_digest,
          }),
        });
        await loadApplications();
        showMessage("Draft approved. This does not submit the application.");
      });
    });
    editor.append(approvalLabel, approveButton);
  }

  const statusControl = createStatusControl(application);
  if (statusControl) editor.append(statusControl);

  const eventForm = createEventForm(application.id);
  editor.append(eventForm);
  card.append(editor);

  const details = document.createElement("details");
  const summary = node("summary", "Application activity");
  const eventList = node("div", undefined, "event-list");
  details.append(summary, eventList);
  details.addEventListener("toggle", async () => {
    if (!details.open || details.dataset.loaded === "true") return;
    try {
      const events = await request(`/applications/${encodeURIComponent(application.id)}/events`);
      eventList.replaceChildren();
      if (!events.length) eventList.append(node("p", "No activity recorded yet."));
      for (const event of events) {
        eventList.append(
          node(
            "p",
            `${new Date(event.created_at).toLocaleString()} · ${event.event_type.replaceAll("_", " ")}${event.notes ? ` — ${event.notes}` : ""}`,
          ),
        );
      }
      details.dataset.loaded = "true";
    } catch (error) {
      showMessage(error.message, "error");
    }
  });
  card.append(details);
  return card;
}

function createStatusControl(application) {
  const nextStatuses = {
    saved: ["drafting", "withdrawn"],
    drafting: ["saved", "withdrawn"],
    ready_for_review: ["drafting", "withdrawn"],
    approved: ["submitted", "withdrawn"],
    submitted: ["interviewing", "rejected", "withdrawn"],
    interviewing: ["rejected", "withdrawn"],
    rejected: [],
    withdrawn: [],
  }[application.status] || [];
  if (!nextStatuses.length) return null;

  const wrapper = node("div", undefined, "card-actions");
  const select = document.createElement("select");
  select.setAttribute("aria-label", "Change application status");
  select.append(new Option("Update status…", ""));
  for (const status of nextStatuses) {
    select.append(new Option(status.replaceAll("_", " "), status));
  }
  const button = node("button", "Update status", "button-secondary");
  button.type = "button";
  button.addEventListener("click", async () => {
    if (!select.value) {
      showMessage("Choose a status first.", "error");
      return;
    }
    const notes = select.value === "submitted"
      ? window.prompt("Confirm you submitted this application yourself. Optional note:")
      : "";
    if (select.value === "submitted" && notes === null) return;
    await withAction(button, async () => {
      await request(`/applications/${encodeURIComponent(application.id)}/status`, {
        method: "POST",
        body: JSON.stringify({ status: select.value, notes: notes || null }),
      });
      await loadApplications();
      showMessage(
        select.value === "submitted"
          ? "Submission recorded. The application was not submitted by this app."
          : "Application status updated.",
      );
    });
  });
  wrapper.append(select, button);
  return wrapper;
}

function createEventForm(applicationId) {
  const form = document.createElement("form");
  form.className = "card-actions";
  const type = document.createElement("select");
  type.setAttribute("aria-label", "Activity type");
  for (const [value, label] of [
    ["note", "Add note"],
    ["follow_up_sent", "Follow-up sent"],
    ["interview_scheduled", "Interview scheduled"],
    ["rejection_received", "Rejection received"],
  ]) {
    type.append(new Option(label, value));
  }
  const input = document.createElement("input");
  input.placeholder = "Optional note";
  input.maxLength = 5000;
  input.setAttribute("aria-label", "Activity note");
  const submit = node("button", "Log activity", "button-secondary");
  submit.type = "submit";
  form.append(type, input, submit);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    await withAction(submit, async () => {
      await request(`/applications/${encodeURIComponent(applicationId)}/events`, {
        method: "POST",
        body: JSON.stringify({ event_type: type.value, notes: input.value || null }),
      });
      input.value = "";
      await loadApplications();
      showMessage("Application activity recorded.");
    });
  });
  return form;
}

async function withAction(button, action) {
  button.disabled = true;
  try {
    await action();
  } catch (error) {
    showMessage(error.message || "The request failed. Please try again.", "error");
  } finally {
    button.disabled = false;
  }
}

document.querySelector("#fact-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const values = formValues(form);
  const button = form.querySelector('button[type="submit"]');
  await withAction(button, async () => {
    await request("/profile/facts", {
      method: "POST",
      body: JSON.stringify(values),
    });
    form.reset();
    await loadFacts();
    showMessage("Fact added as unverified. Confirm it only after checking the evidence.");
  });
});

document.querySelector("#job-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const values = formValues(form);
  const button = form.querySelector('button[type="submit"]');
  const payload = {
    source: "manual",
    title: values.title,
    company: values.company,
    url: values.url,
    location: values.location,
    country: values.country || null,
    remote: form.elements.remote.checked,
    description: values.description,
    required_skills: values.required_skills
      .split(",")
      .map((skill) => skill.trim())
      .filter(Boolean),
  };
  await withAction(button, async () => {
    await request("/jobs", { method: "POST", body: JSON.stringify(payload) });
    form.reset();
    await loadJobs();
    showMessage("Job saved. Check its match against your confirmed profile facts.");
  });
});

document.querySelector("#resume-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  await withAction(button, async () => {
    const result = await request("/resumes", {
      method: "POST",
      body: new FormData(form),
    });
    form.reset();
    await loadResumeCandidates();
    showMessage(
      `${result.filename}: extracted ${result.candidate_count} reviewable fact(s). Nothing has been verified yet.`,
    );
    document.querySelector("#resume-candidates").scrollIntoView({ behavior: "smooth" });
  });
});

document.querySelector("#refresh-facts").addEventListener("click", (event) => {
  withAction(event.currentTarget, loadFacts);
});
document.querySelector("#refresh-jobs").addEventListener("click", (event) => {
  withAction(event.currentTarget, loadJobs);
});
document.querySelector("#refresh-applications").addEventListener("click", async (event) => {
  await withAction(event.currentTarget, async () => {
    await loadJobs();
    await loadApplications();
  });
});
document.querySelector("#refresh-resume-candidates").addEventListener("click", (event) => {
  withAction(event.currentTarget, loadResumeCandidates);
});

async function initialize() {
  try {
    await Promise.all([loadFacts(), loadResumeCandidates(), loadJobs()]);
    await loadApplications();
  } catch (error) {
    showMessage(`Could not load your workspace: ${error.message}`, "error");
  }
}

initialize();
