// Функция для настройки всего документа
#let project(
  work_name: "ЛАБОРАТОРНАЯ РАБОТА",
  report_number: "0",
  discipline: "-",
  variant: "-",
  students: ("-", ),
  group: "-",
  potok: "-",
  teacher_gender: "M",
  teacher: "-",
  city: "Санкт-Петербург",
  year: datetime.today().year(),
  body
) = {
  // Настройки шрифта и страницы
  set text(font: "New Computer Modern", size: 14pt, lang: "ru")
  set page(
    paper: "a4",
    margin: (left: 3cm, right: 1.5cm, top: 2cm, bottom: 2cm),
    numbering: "1",
    number-align: center,
  )

  // Настройка абзацев (отступ первой строки)
  set par(justify: true, first-line-indent: (amount: 1.25cm, all: true), leading: 1.0em)

  // Настройка заголовков (по центру, как в отчете)
  show heading: it => {
    set align(center)
    set text(weight: "bold")
    block(above: 2em, below: 1.5em, it)
  }

  show link: it => {
    set text(blue)
    underline(it)
  }

  // --- ТИТУЛЬНЫЙ ЛИСТ ---
  // Убираем номер страницы на титульнике
  set page(numbering: none)
  
  align(center)[
    #set text(size: 12pt) // Чуть меньше для шапки
    МИНИСТЕРСТВО НАУКИ И ВЫСШЕГО ОБРАЗОВАНИЯ \ РОССИЙСКОЙ ФЕДЕРАЦИИ
    
    #v(1em)
    ФЕДЕРАЛЬНОЕ ГОСУДАРСТВЕННОЕ АВТОНОМНОЕ \ ОБРАЗОВАТЕЛЬНОЕ УЧРЕЖДЕНИЕ ВЫСШЕГО ОБРАЗОВАНИЯ
    
    «Национальный исследовательский университет ИТМО»
    
    #v(1em)
    ФАКУЛЬТЕТ ПРОГРАММНОЙ ИНЖЕНЕРИИ И \ КОМПЬЮТЕРНОЙ ТЕХНИКИ
  ]

  v(4fr) // Гибкий отступ

  align(center)[
    #text(weight: "bold", size: 16pt)[#upper(work_name) №#report_number]
    
    по дисциплине
    
    «#upper(discipline)»
    
    #if (variant != "-") {
        [#v(1em) \ Вариант № #text(weight: "bold")[#variant]]
    }
  ]


  v(3fr)

  // Блок с подписями (сдвинут вправо)
  align(right)[
    #block(width: 50%, 
      if (students.len() == 1) [*Выполнил:* \ #students.join(",\n")] else [*Выполнили:* \ #students.join(",\n")]
      + (if (group != "-") { if (students.len() == 1) [,\ студент группы #group] else [,\ студенты группы #group] } else { [] })
      + (if (potok != "-") [,\ поток #potok] else { [] })
      + [ #v(1em) ] 
      + (if (teacher_gender == "F") [*Проверила:* \ #teacher] else { [*Проверил:* \ #teacher] })
    )
  ]

  v(4fr)

  align(center)[
    г. #city, #year
  ]
  
  pagebreak()

  // --- ОГЛАВЛЕНИЕ ---
  // Включаем нумерацию страниц со 2-й страницы
  set page(numbering: "1")
  counter(page).update(2)

  // Настройка вида оглавления
  // show outline.entry: it => {
  //   text(it.element.body)
  //   box(width: 1fr, repeat[.])
  //   // it.page
  // }
  
  // Заголовок оглавления
  align(center)[#text(size: 16pt, weight: "bold")[Содержание]]
  v(1em)
  outline(title: none, indent: auto, depth: 2)
  pagebreak()

  set par(justify: true, first-line-indent: (amount: 1.25cm, all: true))
  
  set heading(numbering: "1.")

  // --- ОСНОВНОЙ ТЕКСТ ---
  body
}