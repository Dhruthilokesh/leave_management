/* Shared helpers for all pages: CSRF header, safe rendering, busy states,
   feedback messages and global handling of expired sessions. */
(function (window, $) {
  "use strict";

  var csrfToken = $('meta[name="csrf-token"]').attr("content");
  var SAFE_METHODS = /^(GET|HEAD|OPTIONS)$/i;

  // Attach the CSRF token to every state-changing AJAX request.
  $.ajaxSetup({
    beforeSend: function (xhr, settings) {
      if (!SAFE_METHODS.test(settings.type)) {
        xhr.setRequestHeader("X-CSRFToken", csrfToken);
      }
    }
  });

  // A 401 from any /ajax route means the session is gone: go back to login.
  $(document).ajaxError(function (_event, xhr) {
    if (xhr.status === 401 && xhr.responseJSON && xhr.responseJSON.redirect) {
      window.location.assign(xhr.responseJSON.redirect);
    }
  });

  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  var App = {
    api: function (method, url, data) {
      var options = { url: url, method: method, dataType: "json", cache: false };
      if (data !== undefined) {
        options.data = JSON.stringify(data);
        options.contentType = "application/json";
      }
      return $.ajax(options);
    },

    errorMessage: function (xhr, fallback) {
      if (xhr && xhr.responseJSON && xhr.responseJSON.error) { return xhr.responseJSON.error; }
      if (xhr && xhr.status === 0) { return "Cannot reach the server. Check your connection and try again."; }
      return fallback || "Something went wrong. Please try again.";
    },

    // Disable a button and show a spinner while a request is in flight.
    setBusy: function ($btn, busy, busyText) {
      if (busy) {
        if (!$btn.attr("aria-busy")) { $btn.data("label", $btn.text()); }
        $btn.prop("disabled", true).attr("aria-busy", "true").empty()
          .append($("<span>").addClass("spinner-border spinner-border-sm me-2").attr("aria-hidden", "true"))
          .append(document.createTextNode(busyText || "Working…"));
      } else {
        $btn.prop("disabled", false).removeAttr("aria-busy").text($btn.data("label") || $btn.text());
      }
    },

    toast: function (message, type) {
      var $alert = $("<div>").addClass("alert alert-" + (type || "success")).attr("role", "status").text(message);
      $("#toastStack").append($alert);
      setTimeout(function () { $alert.fadeOut(300, function () { $alert.remove(); }); }, 4000);
    },

    showAlert: function ($el, message, type) {
      $el.removeClass("d-none alert-success alert-danger alert-info").addClass("alert-" + (type || "danger")).text(message);
    },

    hideAlert: function ($el) { $el.addClass("d-none").text(""); },

    clearFieldErrors: function ($form) {
      $form.find(".is-invalid").removeClass("is-invalid");
      $form.find(".invalid-feedback").text("");
    },

    // Map {field: message} from the API onto form inputs (text only, never HTML).
    showFieldErrors: function ($form, details) {
      if (!details) { return; }
      $.each(details, function (field, message) {
        var $input = $form.find('[name="' + field.replace(/[^a-z_]/gi, "") + '"]');
        if ($input.length) {
          $input.addClass("is-invalid").siblings(".invalid-feedback").text(message);
        }
      });
    },

    formToObject: function ($form, fields) {
      var data = {};
      $.each(fields, function (_i, name) { data[name] = $.trim($form.find('[name="' + name + '"]').val() || ""); });
      return data;
    },

    statusBadge: function (status) {
      return $("<span>").addClass("status status-" + status).text(status);
    },

    calendarChip: function (isoDate) {
      var parts = String(isoDate).split("-");
      var month = MONTHS[parseInt(parts[1], 10) - 1] || "";
      return $("<div>").addClass("cal-chip").attr("aria-hidden", "true")
        .append($("<span>").addClass("cal-m").text(month + " " + parts[0]))
        .append($("<span>").addClass("cal-d").text(parseInt(parts[2], 10)));
    },

    formatDate: function (isoDate) {
      var parts = String(isoDate).split("-");
      return parseInt(parts[2], 10) + " " + (MONTHS[parseInt(parts[1], 10) - 1] || "") + " " + parts[0];
    },

    dateRange: function (leave) {
      var days = leave.days + (leave.days === 1 ? " day" : " days");
      if (leave.start_date === leave.end_date) { return App.formatDate(leave.start_date) + " (" + days + ")"; }
      return App.formatDate(leave.start_date) + " to " + App.formatDate(leave.end_date) + " (" + days + ")";
    },

    showCache: function (xhr) {
      var state = xhr && xhr.getResponseHeader("X-Cache");
      $("#cacheIndicator").text(state === "HIT" ? "Served from cache" : state === "MISS" ? "Fresh from database" : "");
    },

    renderSummary: function (data) {
      $("#summary [data-key]").each(function () {
        var key = $(this).data("key");
        var value = data.counts && key in data.counts ? data.counts[key] : data[key];
        $(this).text(value === undefined ? "–" : value);
      });
    }
  };

  // Logout via AJAX; the form still works without JavaScript.
  $("#logoutForm").on("submit", function (event) {
    event.preventDefault();
    var $btn = $("#logoutBtn");
    App.setBusy($btn, true, "Logging out…");
    App.api("POST", "/ajax/logout").done(function (res) {
      window.location.assign(res.redirect || "/login");
    }).fail(function () {
      App.setBusy($btn, false);
      App.toast("Could not log out. Try again.", "danger");
    });
  });

  window.App = App;
})(window, jQuery);
