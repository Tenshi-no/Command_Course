/**
 * Аватарки: отрисовка (renderAvatar) и загрузка (AvatarUploader).
 */

/** Рисует аватар пользователя внутри элемента: картинка, если есть, иначе инициал. */
window.renderAvatar = function (el, user) {
  if (!el) return;
  const initial = ((user && (user.name || user.email)) || "?").trim()[0].toUpperCase();
  el.textContent = "";
  if (user && user.avatar) {
    const img = document.createElement("img");
    img.className = "user-avatar__img";
    img.alt = "Аватар";
    img.src = user.avatar;
    el.appendChild(img);
  } else {
    const span = document.createElement("span");
    span.className = "user-avatar__text";
    span.textContent = initial;
    el.appendChild(span);
  }
};

window.AvatarUploader = class {
  /**
   * @param {HTMLElement} el - элемент, по клику на который открывается выбор файла
   * @param {Function} [onUpdate] - коллбек после успешного сохранения
   */
  constructor(el, onUpdate) {
    this.el = el;
    this.onUpdate = onUpdate;
    this.maxSize = 200;
    if (!this.el) return;
    this.el.style.cursor = "pointer";
    this.el.title = "Нажмите, чтобы изменить аватар";
    this.createInput();
    this.el.addEventListener("click", (e) => {
      e.stopPropagation(); // не мешаем меню/кнопкам вокруг
      this.openPicker();
    });
  }

  createInput() {
    this.input = document.createElement("input");
    this.input.type = "file";
    this.input.accept = "image/png, image/jpeg, image/webp";
    this.input.style.display = "none";
    document.body.appendChild(this.input);
    this.input.addEventListener("change", (e) => {
      const f = e.target.files && e.target.files[0];
      if (f) this.handleFile(f);
    });
  }

  openPicker() {
    this.input.value = ""; // можно выбрать тот же файл повторно
    this.input.click();
  }

  async handleFile(file) {
    if (!file.type.startsWith("image/")) {
      return alert("Пожалуйста, выберите картинку (JPG, PNG или WEBP).");
    }
    try {
      const dataUrl = await this.resizeImage(file);
      await this.save(dataUrl);
    } catch (err) {
      alert("Ошибка при обработке изображения: " + err.message);
    }
  }

  // Обрезка в квадрат по центру + сжатие
  resizeImage(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = (e) => {
        const img = new Image();
        img.onload = () => {
          const size = Math.min(img.width, img.height);
          const sx = (img.width - size) / 2;
          const sy = (img.height - size) / 2;
          const canvas = document.createElement("canvas");
          canvas.width = canvas.height = this.maxSize;
          const ctx = canvas.getContext("2d");
          // белый фон, иначе прозрачный PNG станет чёрным при сохранении в JPEG
          ctx.fillStyle = "#fff";
          ctx.fillRect(0, 0, this.maxSize, this.maxSize);
          ctx.drawImage(img, sx, sy, size, size, 0, 0, this.maxSize, this.maxSize);
          resolve(canvas.toDataURL("image/jpeg", 0.85));
        };
        img.onerror = () => reject(new Error("Не удалось прочитать файл"));
        img.src = e.target.result;
      };
      reader.onerror = () => reject(new Error("Ошибка чтения файла"));
      reader.readAsDataURL(file);
    });
  }

  async save(base64Image) {
    try {
      await window.Auth.updateProfile({ avatar: base64Image });
      if (this.onUpdate) this.onUpdate(base64Image);
    } catch (err) {
      alert("Не удалось сохранить аватар: " + err.message);
    }
  }
};
