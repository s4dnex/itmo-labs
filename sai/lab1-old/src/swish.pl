% FACTS

parent(petr, vladimir).
parent(anna, vladimir).
parent(petr, maria).
parent(anna, maria).

parent(alexey, nina).
parent(galina, nina).

parent(yuri, tamara).
parent(maria, tamara).

parent(vladimir, natalya).
parent(nina, natalya).
parent(vladimir, ivan).
parent(nina, ivan).

parent(viktor, oleg).
parent(veronika, oleg).

parent(nikolay, sergey).
parent(olga, sergey).

parent(vadim, alexander).
parent(tamara, alexander).
parent(vadim, darya).
parent(tamara, darya).

parent(natalya, dmitriy).
parent(evgeniy, dmitriy).

parent(sergey, nikita).
parent(natalya, nikita).
parent(sergey, arseniy).
parent(natalya, arseniy).

parent(dmitriy, sophia).
parent(ekaterina, sophia).

parent(dmitriy, mihail).
parent(valeria, mihail).

parent(arseniy, egor).
parent(alina, egor).

% birthdays

birth(anna, 1922).
birth(petr, 1920).
birth(alexey, 1925).
birth(galina, 1928).
birth(yuri, 1945).
birth(maria, 1948).
birth(vladimir, 1945).
birth(nina, 1948).
birth(viktor, 1950).
birth(veronika, 1952).
birth(nikolay, 1946).
birth(olga, 1949).
birth(vadim, 1970).
birth(tamara, 1972).
birth(ivan, 1970).
birth(natalya, 1975).
birth(evgeniy, 1972).
birth(oleg, 1978).
birth(sergey, 1973).
birth(alexander, 1999).
birth(darya, 2002).
birth(ekaterina, 1997).
birth(dmitriy, 1996).
birth(valeria, 1998).
birth(nikita, 2006).
birth(arseniy, 2004).
birth(alina, 2005).
birth(sophia, 2018).
birth(mihail, 2024).
birth(egor, 2026).

% deaths

death(anna, 1995).
death(petr, 1990).
death(alexey, 1998).
death(galina, 2005).
death(yuri, 2010).
death(maria, 2015).
death(viktor, 2008).

% marriages

marriage(petr, anna, 1940).
marriage(alexey, galina, 1946).
marriage(yuri, maria, 1971).
marriage(vladimir, nina, 1968).
marriage(viktor, veronika, 1972).
marriage(nikolay, olga, 1970).
marriage(vadim, tamara, 1998).
marriage(evgeniy, natalya, 1995).
marriage(oleg, natalya, 2018).
marriage(sergey, natalya, 2003).
marriage(dmitriy, ekaterina, 2017).
marriage(dmitriy, valeria, 2022).
marriage(arseniy, alina, 2025).

% divorces

divorce(evgeniy, natalya, 2001).
divorce(sergey, natalya, 2015).
divorce(dmitriy, ekaterina, 2020).




% RULES
% 
% Жив ли человек в указанный год
alive(Person, Date) :- 
    birth(Person, BirthDate), 
    BirthDate =< Date,
    \+ (death(Person, DeathDate), DeathDate =< Date).

% Разведены ли люди к указанному году
single(Person, Date) :- 
    alive(Person, Date),
    \+ married(Person, _, Date).

% Находятся ли люди в действующем браке в указанный год
divorced(Person1, Person2, Date) :- 
    (divorce(Person1, Person2, DivorceDate) ; divorce(Person2, Person1, DivorceDate)), 
    Date >= DivorceDate.

% Холост / Не замужем ли человек в указанный год
married(Person1, Person2, Date) :- 
    (marriage(Person1, Person2, MarriageDate) ; marriage(Person2, Person1, MarriageDate)),
    Date >= MarriageDate,
    \+ divorced(Person1, Person2, Date),
	alive(Person1, Date),
    alive(Person2, Date).

% Братья / сестры (хотя бы один общий родитель)
siblings(Person1, Person2) :- 
    parent(Parent, Person1), 
    parent(Parent, Person2), 
    Person1 \= Person2.

% Полнородные брат / сестра (оба родителя общие)
full_siblings(Person1, Person2) :- 
    parent(Parent1, Person1), 
    parent(Parent2, Person1), 
    Parent1 \= Parent2,
    parent(Parent1, Person2), 
    parent(Parent2, Person2),
    Person1 \= Person2.

% Неполнородные брат / сестра (только один общий родитель)
half_siblings(Person1, Person2) :- 
    siblings(Person1, Person2),
    \+ full_siblings(Person1, Person2).

% Дедушка / Бабушка
grandparent(GrandParent, GrandChild) :- 
    parent(GrandParent, Parent), 
    parent(Parent, GrandChild).

% Прадедушка / Прабабушка
great_grandparent(GreatGrandParent, GreatGrandChild) :- 
    parent(GreatGrandParent, GrandParent), 
    grandparent(GrandParent, GreatGrandChild).

% Тетя / Дядя (брат или сестра родителя)
aunt_or_uncle(AuntOrUncle, NephewOrNiece) :- 
    siblings(AuntOrUncle, Parent), 
    parent(Parent, NephewOrNiece).

% Племянник / Племянница
nephew_or_niece(NephewOrNiece, AuntOrUncle) :- 
    aunt_or_uncle(AuntOrUncle, NephewOrNiece).

% Двоюродные брат / сестра (дети братьев и сестер)
cousin(Cousin1, Cousin2) :- 
    parent(Parent1, Cousin1), 
    parent(Parent2, Cousin2), 
    siblings(Parent1, Parent2).

% Троюродные брат / сестра (дети двоюродных братьев и сестер)
second_cousin(SecondCousin1, SecondCousin2) :- 
    parent(Parent1, SecondCousin1), 
    parent(Parent2, SecondCousin2), 
    cousin(Parent1, Parent2).

% Предок (рекурсивно: родитель, родитель родителя и т.д.)
ancestor(Ancestor, Descendant) :- 
    parent(Ancestor, Descendant).
ancestor(Ancestor, Descendant) :- 
    parent(Parent, Descendant), 
    ancestor(Ancestor, Parent).

% Потомок (обратно предку)
descendant(Descendant, Ancestor) :- 
    ancestor(Ancestor, Descendant).

% Кровные родственники (имеют общего предка)
blood_relative(Person1, Person2) :- 
    ancestor(Ancestor, Person1), 
    ancestor(Ancestor, Person2), 
    Person1 \= Person2.

% Тесть / Теща / Свекор / Свекровь (родитель супруга)
parent_in_law(ParentInLaw, Person, Date) :- 
    married(Person, Spouse, Date), 
    parent(ParentInLaw, Spouse).

% Шурин / Деверь / Золовка / Свояченица (родственники через брак)
sibling_in_law(SiblingInLaw, Person, Date) :- 
    (married(Person, Spouse, Date), siblings(Spouse, SiblingInLaw)) ;
    (siblings(Person, Sibling), married(Sibling, SiblingInLaw, Date)).

% Отчим / Мачеха
step_parent(StepParent, Child, Date) :- 
    parent(Parent, Child), 
    married(Parent, StepParent, Date), 
    \+ parent(StepParent, Child).

% Сводные брат / сестра (дети отчима/мачехи без общих биологических родителей)
step_sibling(StepSibling1, StepSibling2, Date) :- 
    step_parent(StepParent, StepSibling1, Date), 
    parent(StepParent, StepSibling2), 
    \+ siblings(StepSibling1, StepSibling2).

% Человек вступал в брак более одного раза
multiple_marriages(Person) :- 
    (marriage(Person, Spouse1, _) ; marriage(Spouse1, Person, _)),
    (marriage(Person, Spouse2, _) ; marriage(Spouse2, Person, _)),
    Spouse1 \= Spouse2.

% Точный возраст человека в заданный год (или возраст на момент смерти)
age(Person, Date, Age) :- 
    birth(Person, BirthDate), 
    BirthDate =< Date,
    (alive(Person, Date) ->  
    	Age is Date - BirthDate ;
    	(death(Person, DeathDate), DeathDate =< Date, Age is DeathDate - BirthDate)
    ).

% Несовершеннолетний (младше 18 лет на указанный год)
minor(Person, Date) :- 
    age(Person, Date, Age), 
    Age < 18.

% Совершеннолетний (18 лет и старше на указанный год)
adult(Person, Date) :- 
    age(Person, Date, Age), 
    Age >= 18.

% Пенсионер (65 лет и старше на указанный год)
pensioner(Person, Date) :- 
    age(Person, Date, Age), 
    Age >= 65.

% Сирота (оба биологических родителя умерли к указанному году)
orphan(Person, Date) :- 
    alive(Person, Date),
    parent(Parent1, Person), 
    parent(Parent2, Person), 
    Parent1 \= Parent2,
    death(Parent1, Parent1DeathDate), 
    Parent1DeathDate =< Date,
    death(Parent2, Parent2DeathDate), 
    Parent2DeathDate =< Date.

% Вдовец / Вдова (супруг умер, брак не был расторгнут разводом, и человек не состоит в браке на указанную дату)
widowed(Person, Date) :- 
    alive(Person, Date),
    (marriage(Person, Spouse, MarriageDate) ; marriage(Spouse, Person, MarriageDate)),
    MarriageDate =< Date,
    death(Spouse, SpouseDeathDate), 
    SpouseDeathDate =< Date,
    \+ divorced(Person, Spouse, SpouseDeathDate),
    \+ married(Person, _, Date).

% Первенец (старший ребенок у данного родителя)
first_born(Child, Parent) :- 
    parent(Parent, Child),
    birth(Child, ChildBirthDate),
    \+ (parent(Parent, Sibling), 
    Sibling \= Child, 
    birth(Sibling, SiblingBirthDate), 
    SiblingBirthDate < ChildBirthDate).

% Младший ребенок у данного родителя
youngest_child(Child, Parent) :- 
    parent(Parent, Child),
    birth(Child, ChildBirthDate),
    \+ (parent(Parent, Sibling), 
    Sibling \= Child, 
	birth(Sibling, SiblingBirthDate), 
	SiblingBirthDate > ChildBirthDate).

% Единственный ребенок (человек, у которого нет братьев и сестер)
only_child(Person) :- 
    parent(_, Person),
    \+ siblings(Person, _).