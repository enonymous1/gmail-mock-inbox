/* Client-side search for the read-only frozen demo.
   Mirrors src/gmail_mock/search.py operator semantics over the shipped
   search-index.json. Unsupported operators and bad values raise a
   visible error instead of silently returning wrong results.
   Pure logic is exported for node --test; browser wiring is guarded. */
(function () {
  "use strict";

  var FIELDS = ["from", "to", "subject", "label", "in", "is", "has",
    "larger", "smaller", "after", "before"];
  var TOKEN_RE = /[A-Za-z]+:\([^)]*\)|\([^)]*\)|[A-Za-z]+:"[^"]+"|"[^"]+"|\S+/g;
  var FIELD_PAREN_RE = /^([A-Za-z]+):\((.*)\)$/;
  var FIELD_QUOTED_RE = /^([A-Za-z]+):"(.*)"$/;
  var SIZE_RE = /^(\d+(?:\.\d+)?)\s*([kmg]?b?)?$/i;

  function parseSize(value) {
    var m = SIZE_RE.exec(String(value).trim());
    if (!m) return null;
    var mult = { "": 1, b: 1, k: 1024, kb: 1024, m: 1048576,
      mb: 1048576, g: 1073741824, gb: 1073741824 }[(m[2] || "").toLowerCase()];
    return Math.floor(parseFloat(m[1]) * mult);
  }

  function parseDate(value) {
    var parts = String(value).trim().split("-");
    if (parts.length !== 3) return null;
    var y = Number(parts[0]), mo = Number(parts[1]), d = Number(parts[2]);
    var when = new Date(Date.UTC(y, mo - 1, d));
    if (when.getUTCFullYear() !== y || when.getUTCMonth() !== mo - 1 ||
        when.getUTCDate() !== d) return null;
    return when;
  }

  function splitAlts(inner) {
    return inner.trim().split(/\s+OR\s+|\s+/i).filter(Boolean);
  }

  function validateClause(clause) {
    var v = clause.value.toLowerCase();
    if (clause.field === "is" &&
        ["read", "unread", "starred", "important"].indexOf(v) === -1) {
      throw new Error("Unsupported is: value \"" + clause.value +
        "\". Supported: is:read, is:unread, is:starred, is:important.");
    }
    if (clause.field === "in" &&
        ["inbox", "sent", "starred", "spam", "trash", "all", "allmail"]
          .indexOf(v) === -1) {
      throw new Error("Unsupported in: value \"" + clause.value +
        "\". Supported: in:inbox, in:sent, in:starred, in:spam, in:trash, in:all.");
    }
    if ((clause.field === "larger" || clause.field === "smaller") &&
        parseSize(clause.value) === null) {
      throw new Error("Could not parse size \"" + clause.value +
        "\" for " + clause.field + ":. Try larger:5M or smaller:500K.");
    }
    if ((clause.field === "after" || clause.field === "before") &&
        parseDate(clause.value) === null) {
      throw new Error("Could not parse date \"" + clause.value +
        "\" for " + clause.field + ":. Use YYYY-MM-DD.");
    }
  }

  function parseQuery(query) {
    var groups = [[]];
    var tokens = String(query || "").match(TOKEN_RE) || [];
    tokens.forEach(function (tok) {
      if (tok.toUpperCase() === "OR") { groups.push([]); return; }
      var negated = tok.charAt(0) === "-";
      if (negated) {
        tok = tok.slice(1);
        if (!tok) return;
      }
      var clause = null;
      var m = FIELD_PAREN_RE.exec(tok);
      if (m && ["from", "to", "subject", "has"].indexOf(m[1].toLowerCase()) !== -1) {
        clause = { field: m[1].toLowerCase(), value: m[2], negated: negated,
          alts: splitAlts(m[2]) };
      } else if (m) {
        throw new Error("Unsupported operator \"" + m[1].toLowerCase() +
          ":(...)\". Supported operators: " + FIELDS.join(", ") + ".");
      } else if (tok.length >= 2 && tok.charAt(0) === "(" &&
                 tok.charAt(tok.length - 1) === ")") {
        clause = { field: "text", value: tok.slice(1, -1), negated: negated,
          alts: splitAlts(tok.slice(1, -1)) };
      } else if ((m = FIELD_QUOTED_RE.exec(tok)) &&
                 ["from", "to", "subject", "label"].indexOf(m[1].toLowerCase()) !== -1) {
        clause = { field: m[1].toLowerCase(), value: m[2], negated: negated };
      } else if (m) {
        throw new Error("Unsupported operator \"" + m[1].toLowerCase() +
          ":\". Supported operators: " + FIELDS.join(", ") + ".");
      } else if (tok.length >= 2 && tok.charAt(0) === '"' &&
                 tok.charAt(tok.length - 1) === '"') {
        clause = { field: "text", value: tok.slice(1, -1), negated: negated };
      } else if (tok.indexOf(":") !== -1) {
        var field = tok.split(":", 1)[0].toLowerCase();
        var value = tok.slice(tok.indexOf(":") + 1);
        if (FIELDS.indexOf(field) === -1) {
          throw new Error("Unsupported operator \"" + field +
            ":\". Supported operators: " + FIELDS.join(", ") + ".");
        }
        clause = { field: field, value: value, negated: negated };
      } else {
        clause = { field: "text", value: tok, negated: negated };
      }
      validateClause(clause);
      groups[groups.length - 1].push(clause);
    });
    groups = groups.filter(function (g) { return g.length; });
    return groups.length ? groups : [[]];
  }

  function haystack(msg) {
    return [msg.from_name, msg.from_email, msg.subject, msg.snippet, msg.body]
      .join(" ").toLowerCase();
  }

  function fieldText(msg, field) {
    if (field === "from") return (msg.from_name + " " + msg.from_email).toLowerCase();
    if (field === "to") return String(msg.to || "").toLowerCase();
    if (field === "subject") return String(msg.subject || "").toLowerCase();
    return haystack(msg);
  }

  function clauseMatches(msg, clause) {
    var v = clause.value.toLowerCase();
    if (clause.alts) {
      var hay = fieldText(msg, clause.field);
      return clause.alts.some(function (alt) {
        return hay.indexOf(alt.toLowerCase()) !== -1;
      });
    }
    switch (clause.field) {
      case "text": return haystack(msg).indexOf(v) !== -1;
      case "from": return fieldText(msg, "from").indexOf(v) !== -1;
      case "to": return fieldText(msg, "to").indexOf(v) !== -1;
      case "subject": return fieldText(msg, "subject").indexOf(v) !== -1;
      case "label":
        return (msg.labels || []).some(function (lab) {
          return lab.toLowerCase() === v;
        });
      case "in":
        if (v === "inbox") return (msg.labels || []).indexOf("INBOX") !== -1;
        if (v === "starred") return Boolean(msg.starred);
        if (v === "sent") return (msg.labels || []).indexOf("SENT") !== -1;
        if (v === "spam") return (msg.labels || []).indexOf("SPAM") !== -1;
        if (v === "trash") return (msg.labels || []).indexOf("TRASH") !== -1;
        return true; /* all / allmail, validated earlier */
      case "is":
        if (v === "read") return Boolean(msg.read);
        if (v === "unread") return !msg.read;
        if (v === "starred") return Boolean(msg.starred);
        return Boolean(msg.important);
      case "has":
        if (v === "attachment") return Boolean(msg.has_attachment);
        return haystack(msg).indexOf(v) !== -1;
      case "larger": return Number(msg.size_bytes || 0) > parseSize(clause.value);
      case "smaller": return Number(msg.size_bytes || 0) < parseSize(clause.value);
      case "after":
      case "before": {
        var msgDate = parseDate(String(msg.date || "").slice(0, 10));
        if (!msgDate) return false;
        var limit = parseDate(clause.value);
        return clause.field === "after" ? msgDate > limit : msgDate < limit;
      }
      default: return false;
    }
  }

  function matches(msg, groups) {
    return groups.some(function (group) {
      return group.every(function (clause) {
        var hit = clauseMatches(msg, clause);
        return clause.negated ? !hit : hit;
      });
    });
  }

  function searchMessages(messages, query) {
    if (!String(query || "").trim()) {
      return messages.slice().sort(function (a, b) {
        return String(b.date).localeCompare(String(a.date));
      });
    }
    var groups = parseQuery(query);
    return messages.filter(function (msg) { return matches(msg, groups); })
      .sort(function (a, b) {
        return String(b.date).localeCompare(String(a.date));
      });
  }

  var api = { parseQuery: parseQuery, searchMessages: searchMessages,
    parseSize: parseSize };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }

  if (typeof document === "undefined") return;

  document.addEventListener("DOMContentLoaded", function () {
    var status = document.getElementById("searchStatus");
    var list = document.getElementById("searchResults");
    if (!status || !list) return;
    var query = new URLSearchParams(window.location.search).get("q") || "";
    var input = document.querySelector("form.search input[name=q]");
    if (input && query) input.value = query;
    var messageUrl = list.getAttribute("data-message-url") || "message/__ID__.html";
    fetch(new URL("search-index.json", document.baseURI))
      .then(function (resp) {
        if (!resp.ok) throw new Error("index returned " + resp.status);
        return resp.json();
      })
      .then(function (messages) {
        var results;
        try {
          results = searchMessages(messages, query);
        } catch (err) {
          status.textContent = err.message;
          status.className = "search-status banner error";
          return;
        }
        status.textContent = query
          ? results.length + " result(s) for \"" + query + "\""
          : results.length + " messages. Type a query above to search.";
        results.slice(0, 200).forEach(function (msg) {
          var li = document.createElement("li");
          var link = document.createElement("a");
          link.className = "r-subject";
          link.href = messageUrl.replace("__ID__", encodeURIComponent(msg.id));
          link.textContent = msg.subject;
          var meta = document.createElement("div");
          meta.className = "r-meta";
          meta.textContent = msg.from_name + " <" + msg.from_email + "> · " +
            String(msg.date).slice(0, 10) +
            (msg.labels && msg.labels.length ? " · " + msg.labels.join(", ") : "");
          var snippet = document.createElement("div");
          snippet.className = "muted";
          snippet.textContent = msg.snippet || "";
          li.appendChild(link);
          li.appendChild(meta);
          li.appendChild(snippet);
          list.appendChild(li);
        });
        if (results.length > 200) {
          var more = document.createElement("li");
          more.className = "muted";
          more.textContent = "Showing the newest 200. Narrow the query to see the rest.";
          list.appendChild(more);
        }
        if (!results.length) {
          var none = document.createElement("li");
          none.className = "muted";
          none.textContent = "No messages match. Try clearing the search.";
          list.appendChild(none);
        }
      })
      .catch(function (err) {
        status.textContent = "Search index failed to load (" + err.message +
          "). The inbox and label pages still work.";
        status.className = "search-status banner error";
      });
  });
})();
