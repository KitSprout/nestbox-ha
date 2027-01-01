// In the dashboard's page (nginx's nestbox.conf puts it in): a link to another site opens in a tab of its own, as such
// sites refuse to be shown in the panel's frame. At the click, since the page makes links anew while it is open.
document.addEventListener("click", function (event) {
  var link = event.target.closest && event.target.closest("a[href]");
  if (link && link.origin !== location.origin) { link.target = "_blank"; link.rel = "noopener"; }
}, true);
