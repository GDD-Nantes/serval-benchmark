// Filter the rows of a result table: each query is one <tbody data-q="...">.
document.querySelectorAll("input[data-filter]").forEach(function (input) {
  var table = document.getElementById(input.getAttribute("data-filter"));
  if (!table) { return; }
  input.addEventListener("input", function () {
    var words = input.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    table.querySelectorAll("tbody").forEach(function (group) {
      var key = (group.getAttribute("data-q") || "").toLowerCase();
      group.hidden = words.length > 0 && !words.some(function (w) { return key.indexOf(w) !== -1; });
    });
  });
});
