(() => {
  const tree = document.querySelector('.winter-tree');
  if (!tree) return;
  tree.addEventListener('click', () => {
    tree.classList.remove('shake-tree');
    // Restart the short animation on repeated taps.
    void tree.offsetWidth;
    tree.classList.add('shake-tree');
  });
})();
