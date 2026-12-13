/* A dropdown whose list is drawn by the page, not by the browser.
 *
 * Some browsers — and any page shown inside another page, such as a preview
 * frame — never show the browser's own list for a <select>. The box looks
 * normal, and a tap does nothing. This script keeps the <select> (so the form
 * still sends its name and value) but draws the list itself.
 *
 * Use it on a select by adding the attribute:  <select data-picker ...>
 * Without JavaScript the plain select stays visible and works as before.
 */
(function () {
  'use strict';

  function textOf(option) {
    return (option.textContent || '').replace(/\s+/g, ' ').trim();
  }

  function build(select) {
    if (select.dataset.pickerReady === '1') return;
    if (select.multiple || select.options.length < 2) return;
    select.dataset.pickerReady = '1';

    var wrap = document.createElement('div');
    wrap.className = 'picker';

    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'picker-btn';
    button.setAttribute('aria-haspopup', 'listbox');
    button.setAttribute('aria-expanded', 'false');
    var label = document.createElement('span');
    label.className = 'picker-text';
    button.appendChild(label);

    var list = document.createElement('ul');
    list.className = 'picker-list';
    list.setAttribute('role', 'listbox');
    list.hidden = true;

    var items = [];
    Array.prototype.forEach.call(select.options, function (option, index) {
      var li = document.createElement('li');
      var item = document.createElement('button');
      item.type = 'button';
      item.setAttribute('role', 'option');
      item.textContent = textOf(option);
      item.addEventListener('click', function () {
        select.selectedIndex = index;
        select.dispatchEvent(new Event('input', { bubbles: true }));
        select.dispatchEvent(new Event('change', { bubbles: true }));
        paint();
        close();
        button.focus();
      });
      li.appendChild(item);
      list.appendChild(li);
      items.push(item);
    });

    function paint() {
      var option = select.options[select.selectedIndex] || select.options[0];
      label.textContent = option ? textOf(option) : '';
      items.forEach(function (item, index) {
        item.setAttribute('aria-selected', index === select.selectedIndex ? 'true' : 'false');
      });
    }

    function open() {
      // Keep the whole list on the screen: open upward when the box sits low,
      // and never grow past the space that is left.
      var rect = button.getBoundingClientRect();
      var below = window.innerHeight - rect.bottom - 16;
      var above = rect.top - 16;
      var up = below < 220 && above > below;
      list.classList.toggle('is-up', up);
      list.style.maxHeight = Math.min(320, Math.max(140, up ? above : below)) + 'px';
      list.hidden = false;
      button.setAttribute('aria-expanded', 'true');
      var current = items[select.selectedIndex] || items[0];
      if (current) current.focus();
    }

    function close() {
      list.hidden = true;
      button.setAttribute('aria-expanded', 'false');
    }

    button.addEventListener('click', function (event) {
      event.preventDefault();
      if (list.hidden) open(); else close();
    });

    list.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') {
        close();
        button.focus();
      }
    });

    document.addEventListener('click', function (event) {
      if (!wrap.contains(event.target)) close();
    });
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && !list.hidden) {
        close();
        button.focus();
      }
    });
    select.addEventListener('change', paint);

    select.parentNode.insertBefore(wrap, select);
    wrap.appendChild(select);
    wrap.appendChild(button);
    wrap.appendChild(list);
    select.hidden = true;
    paint();
  }

  function start() {
    Array.prototype.forEach.call(document.querySelectorAll('select[data-picker]'), build);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
})();
