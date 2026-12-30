"use strict";
/* Node tests for the frozen demo client-side search (search.js).
   Run: node --test tests/js/test_search.test.js */
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const { searchMessages, parseQuery } = require(path.join(
  __dirname, "..", "..", "src", "gmail_mock", "static", "search.js"
));

const MESSAGES = [
  { id: "msg-1", from_name: "Amazon", from_email: "orders@amazon.example.com",
    to: "me@example.com", subject: "Your order shipped", snippet: "arriving",
    body: "track your package unsubscribe", labels: ["INBOX", "Amazon"],
    read: false, starred: true, important: false, has_attachment: true,
    size_bytes: 6 * 1024 * 1024, date: "2026-12-29T10:00:00Z" },
  { id: "msg-2", from_name: "Home Depot", from_email: "receipts@homedepot.example.com",
    to: "me@example.com", subject: "Receipt", snippet: "total",
    body: "thanks for shopping", labels: ["INBOX", "Home Depot"],
    read: true, starred: false, important: true, has_attachment: false,
    size_bytes: 2048, date: "2026-12-20T10:00:00Z" },
  { id: "msg-3", from_name: "Facebook", from_email: "notify@facebookmail.com",
    to: "me@example.com", subject: "URGENT action", snippet: "alert",
    body: "unsubscribe here", labels: ["SPAM"],
    read: false, starred: false, important: false, has_attachment: true,
    size_bytes: 12 * 1024 * 1024, date: "2026-11-01T10:00:00Z" },
];

function ids(query) {
  return searchMessages(MESSAGES, query).map((m) => m.id);
}

test("free text and field operators", () => {
  assert.deepEqual(ids("package"), ["msg-1"]);
  assert.deepEqual(ids("from:amazon.example.com"), ["msg-1"]);
  assert.deepEqual(ids("subject:receipt"), ["msg-2"]);
  assert.deepEqual(ids('label:"Home Depot"'), ["msg-2"]);
  assert.deepEqual(ids("to:me@example.com"), ["msg-1", "msg-2", "msg-3"]);
});

test("is, in, has, size, and date operators", () => {
  assert.deepEqual(ids("is:unread"), ["msg-1", "msg-3"]);
  assert.deepEqual(ids("is:starred"), ["msg-1"]);
  assert.deepEqual(ids("is:important"), ["msg-2"]);
  assert.deepEqual(ids("in:spam"), ["msg-3"]);
  assert.deepEqual(ids("in:all"), ["msg-1", "msg-2", "msg-3"]);
  assert.deepEqual(ids("has:attachment larger:5M"), ["msg-1", "msg-3"]);
  assert.deepEqual(ids("smaller:500K"), ["msg-2"]);
  assert.deepEqual(ids("after:2026-12-01"), ["msg-1", "msg-2"]);
  assert.deepEqual(ids("before:2026-12-01"), ["msg-3"]);
});

test("negation, OR, phrases, and parenthesised alternatives", () => {
  assert.deepEqual(ids("has:unsubscribe -urgent"), ["msg-1"]);
  assert.deepEqual(ids("from:amazon.example.com OR subject:receipt"),
    ["msg-1", "msg-2"]);
  assert.deepEqual(ids('"order shipped"'), ["msg-1"]);
  assert.deepEqual(
    ids("from:(facebookmail.com OR twitter.com) has:unsubscribe -urgent larger:10M"),
    []);
  assert.deepEqual(ids("from:(amazon.example.com OR facebookmail.com)"),
    ["msg-1", "msg-3"]);
});

test("unsupported operators fail visibly, never silently", () => {
  assert.throws(() => parseQuery("category:promotions"), /Unsupported operator/);
  assert.throws(() => parseQuery("is:snoozed"), /Unsupported is: value/);
  assert.throws(() => parseQuery("in:chats"), /Unsupported in: value/);
  assert.throws(() => parseQuery("larger:banana"), /Could not parse size/);
  assert.throws(() => parseQuery("after:next-week"), /Could not parse date/);
});
