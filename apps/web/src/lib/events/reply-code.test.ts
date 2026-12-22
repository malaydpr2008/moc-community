import assert from "node:assert/strict";
import test from "node:test";

import { OFFLINE_REPLY } from "../connection.ts";
import { replyCode, syncRejectionReply } from "./reply-code.ts";

test("replyCode reports a request that never reached the site as offline", () => {
  assert.equal(replyCode(OFFLINE_REPLY), "offline");
  assert.equal(replyCode({ status: 0, error: null }), "offline");
});

test("replyCode reports a throttled request as rate_limited, whatever its body says", () => {
  assert.equal(
    replyCode({ status: 429, error: "Request was throttled.", errorBody: { detail: "x" } }),
    "rate_limited",
  );
});

test("replyCode returns the API code and never the detail text", () => {
  assert.equal(
    replyCode({
      status: 409,
      error: "category_full",
      errorBody: { code: "category_full", detail: "category_full" },
    }),
    "category_full",
  );
  assert.equal(
    replyCode({ status: 404, error: "No Festival matches the given query.", errorBody: {} }),
    "",
  );
  assert.equal(replyCode({ status: 500, error: "Server error", errorBody: null }), "");
});

test("replyCode explains sign-in refusals that carry no code", () => {
  const notSignedIn = { detail: "Authentication credentials were not provided." };
  assert.equal(replyCode({ status: 401, error: "x", errorBody: notSignedIn }), "login_required");
  assert.equal(
    replyCode({ status: 403, error: "x", errorBody: notSignedIn }),
    "signed_out_or_forbidden",
  );
  assert.equal(
    replyCode({ status: 403, error: "forbidden", errorBody: { code: "forbidden" } }),
    "forbidden",
  );
  assert.equal(
    replyCode({
      status: 401,
      error: "x",
      errorBody: { code: "login_required_for_withdraw" },
    }),
    "login_required_for_withdraw",
  );
});

test("replyCode ignores codes that are not plain message keys", () => {
  assert.equal(replyCode({ status: 400, error: null, errorBody: { code: "a.b" } }), "");
  assert.equal(replyCode({ status: 400, error: null, errorBody: { code: 12 } }), "");
});

test("syncRejectionReply keeps the site's code and drops English sentences", () => {
  assert.equal(
    replyCode(
      syncRejectionReply({ status: "REJECTED_INVALID", error_code: "", detail: "no_qualifiers" }),
    ),
    "no_qualifiers",
  );
  assert.equal(
    replyCode(
      syncRejectionReply({
        status: "REJECTED_INVALID",
        error_code: "entry_limit_exceeded",
        detail: "entry_limit_exceeded",
      }),
    ),
    "entry_limit_exceeded",
  );
  assert.equal(
    replyCode(
      syncRejectionReply({
        status: "REJECTED_INVALID",
        error_code: "",
        detail: "order_number must be an integer.",
      }),
    ),
    "",
  );
});

test("syncRejectionReply turns a permission refusal without a code into forbidden", () => {
  assert.equal(
    replyCode(
      syncRejectionReply({
        status: "REJECTED_FORBIDDEN",
        detail: "Only Festival Organizers or Admins can manage performance lineups.",
      }),
    ),
    "forbidden",
  );
  assert.equal(
    replyCode(syncRejectionReply({ status: "REJECTED_FORBIDDEN", detail: "activity_not_live" })),
    "activity_not_live",
  );
});
