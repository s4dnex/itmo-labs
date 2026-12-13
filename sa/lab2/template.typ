#let project(
  work_type: "ЛАБОРАТОРНАЯ РАБОТА",
  report_number: "0",
  discipline: "-",
  variant: "-",
  work_name: "-",
  student: "-",
  group: "-",
  potok: "-",
  teacher_gender: "M",
  teacher: "-",
  city: "Санкт-Петербург",
  year: datetime.today().year(),
  body
) = {
  // Шрифт
  set text(font: "New Computer Modern", size: 14pt, lang: "ru")
  
  // Формат страницы
  set page(
    paper: "a4",
    margin: (left: 3cm, right: 1.5cm, top: 2cm, bottom: 2cm),
    numbering: "1",
    number-align: center,
  )

  // Абзацы
  set par(
    justify: true, 
    first-line-indent: (amount: 1.25cm, all: true), 
    leading: 1.0em
  )

  // Заголовки
  show heading: it => {
    set align(center)
    set text(weight: "bold")
    block(above: 2em, below: 1.5em, it)
  }

  // Ссылки
  show link: it => {
    set text(blue)
    underline(it)
  }

  // Титульный лист 
  set page(numbering: none)
  
  align(center)[
    #set text(size: 12pt)
    МИНИСТЕРСТВО НАУКИ И ВЫСШЕГО ОБРАЗОВАНИЯ \ РОССИЙСКОЙ ФЕДЕРАЦИИ
    
    #v(1em)
    ФЕДЕРАЛЬНОЕ ГОСУДАРСТВЕННОЕ АВТОНОМНОЕ \ ОБРАЗОВАТЕЛЬНОЕ УЧРЕЖДЕНИЕ ВЫСШЕГО ОБРАЗОВАНИЯ
    
    «Национальный исследовательский университет ИТМО»
    
    #v(1em)
    ФАКУЛЬТЕТ ПРОГРАММНОЙ ИНЖЕНЕРИИ И \ КОМПЬЮТЕРНОЙ ТЕХНИКИ
  ]

  v(4fr)

  align(center)[
    #text(weight: "bold", size: 16pt)[#work_type №#report_number]
    
    по дисциплине
    
    «#upper(discipline)»

    #if (work_name != "-") { 
      v(3em) 
      align(center)[
        #text(size: 16pt, weight: "bold")[#work_name]
      ]
    }
    
    #if (variant != "-") {
        [#v(1em) \ Вариант: \ #text(weight: "bold")[#variant]]
    }
  ]

  v(3fr)

  align(right)[
    #block(width: 50%, [
      *Выполнил:* \ #student] 
      + (if (group != "-") [,\ студент группы #group] else { [] })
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

  // --- Содержание ---
  set text(size: 14pt)
  
  // Начинаем нумерацию страниц после титульника
  set page(numbering: "1")
  counter(page).update(2) // Титульник - 1 (скрыт), Содержание - 2

  // Настройка заголовка содержания
  show outline.entry: it => {
    it
  }
  
  outline(title: align(center)[Содержание], indent: auto)
  
  pagebreak()

  // --- Основной контент ---
  
  // Настройка абзацев (красная строка, выравнивание по ширине)  
  set par(justify: true, first-line-indent: (amount: 1.25cm, all: true))
  
  // Настройка заголовков (нумерация, отступы)
  let my-numbering(..nums) = {
    let vals = nums.pos()
    vals.at(0) -= 1 // Вычитаем 1 из первого уровня (1 -> 0)
    let str-vals = vals.map(str)
    if vals.len() == 1 {
      str-vals.at(0) + "." // Точка в конце для уровня 0., 1.
    } else {
      str-vals.join(".")   // Для 0.1, 1.2 без точки
    }
  }

  set heading(numbering: my-numbering)

  
  show heading: it => {
    // Определяем размер шрифта в зависимости от уровня заголовка
    let fontSize = if it.level == 1 {
      22pt
    } else if it.level == 2 {
      18pt
    } else {
      16pt
    }

    set align(center) // Центрирование
    set text(weight: "regular", size: fontSize) // Не жирный, крупный шрифт
    
    block(above: 2em, below: 1.5em)[
      #if it.numbering != none {
        counter(heading).display()
        h(0.5em)
      }
      #it.body
    ]
  }

  show link: set text(fill: blue)
  show link: underline
  show ref: it => {
    let el = it.element
    if el != none and el.func() == heading {
      // 1. Получаем массив чисел счетчика (например, (4, 1))
      let vals = counter(heading).at(el.location())
      
      // 2. Применяем вашу функцию my-numbering к этим числам
      // Функция 'numbering' применит ваш алгоритм (вычтет 1 и склеит точки)
      let formatted-num = numbering(my-numbering, ..vals)

      // Для остальных уровней просто выводим номер (напр. "3.")
      return link(el.location())[пункт #formatted-num]
    }
    it
  }
  
  // Настройка списков (чтобы были похожи на стандартные)
  // set list(indent: 1.25cm)
  // set enum(indent: 1.25cm)

  body
}