# Epic Games RO

Scanner pentru indexul oficial https://store.epicgames.com/publisher-index/.
Filtrează strict câmpul public contact.country al publisherului, nu limba jocului, piața sau numele studioului. Datele lipsă sunt excluse. Nu colectează e-mailuri, telefoane sau adrese stradale. Păstrează orașul, țara, publisherul, numele juridic și ID-urile ofertelor. Linkul din CSV este o căutare după titlu, pentru că indexul nu include slug-ul produsului.

## Rulare
Python 3.10+ fără dependențe externe:
```sh
python scraper.py --limit 10 --delay 1.5
python scraper.py --continuous --limit 10 --pause 1800
```

games.csv se actualizează atomic după fiecare pagină; state.json păstrează pagina următoare, datele și progresul. La erori HTTP, scanarea se oprește și respectă perioada de așteptare. După o trecere completă, următoarea rulare începe o actualizare. GitHub Actions este programat la fiecare 30 de minute și poate fi pornit manual.

Indexul este dinamic și include oferte denumite de Epic Games; nu garantează toate jocurile sau o distincție perfectă între jocuri și alte produse. Un publisher român nu înseamnă neapărat că jocul este dezvoltat în România, și invers. Ofertele cu un publisher fără țară publică nu sunt incluse. Respectă limitele și condițiile serviciului.
