/****************************************************************************************\
 * Projekt: Zufahrtssteuerung
 * program kurtzbeschreib: Steuerung eines Parkplatses mit 4 Plaetzen und
 * Lichtschranken
 * Autor: Achermann, Nils
 * Datum: 09.03.2026
 * Version: 1 (teil2)
\****************************************************************************************/

//=================================Includes=====================================
#include <stm32f10x.h> // Mikrocontrollertyp
#include "TouchP0P1.h" // P0/P1,8Bit,Touchscreen

#ifndef __MAIN_H
#define __MAIN_H

// Definitionen fuer die Eingaenge an Port 0
#define LS_EINFAHRT (P0_0) // Lichtschranke Einfahrt
#define LS_AUSFAHRT (P0_1) // Lichtschranke Ausfahrt
#define SENSOR_P1 (P0_2)   // Belegungssensor Parkplats 1
#define SENSOR_P2 (P0_3)   // Belegungssensor Parkplats 2
#define SENSOR_P3 (P0_4)   // Belegungssensor Parkplats 3
#define SENSOR_P4 (P0_5)   // Belegungssensor Parkplats 4
#define T_RESET (P0_7)     // Reset Taste fuer Operator

// Definitionen fuer die Ausgaenge an Port 1
#define LED_GRUEN (P1_6) // Einfahrt frei (Gruen)
#define LED_ROT (P1_7)   // Einfahrt gesperrt (Rot)
#define WL_P4 (P1_5)     // Warnleuchte Parkplats 4
#define WL_P3 (P1_4)     // Warnleuchte Parkplats 3
#define WL_P2 (P1_3)     // Warnleuchte Parkplats 2
#define WL_P1 (P1_2)     // Warnleuchte Parkplats 1
#define WARN_PW (P1_0)   // Warnlampe beim Parkwaechter

// Hilfsmakros zum Setzen der Ausgaenge
#define GRUEN_EIN (P1_6 = 1)
#define GRUEN_AUS (P1_6 = 0)
#define ROT_EIN (P1_7 = 1)
#define ROT_AUS (P1_7 = 0)
#define WARN_EIN (P1_0 = 1)
#define WARN_AUS (P1_0 = 0)

#endif /* __MAIN_H */

int main(void) {
  // Initialisierung des Touchscreens
  InitTouchP0P1("1");

  // Variablen Definitionen
  int State = 0;       // Zustandsvariable fuer FSM
  int FZ_Count = 0;    // Anzahl Fahrzeuge im Parkraum
  int PP_Occupied = 0; // Summe der belegten Parkplaetze

  int LS_EI_Alt = 0;  // Merker fuer Flanke Einfahrt
  int LS_AU_Alt = 0;  // Merker fuer Flanke Ausfahrt
  int LS_EI_Pflk = 0; // Positive Flanke Einfahrt
  int LS_AU_Pflk = 0; // Positive Flanke Ausfahrt

  int T_P1 = 0; // Timer fuer Parkplats 1
  int T_P2 = 0; // Timer fuer Parkplats 2
  int T_P3 = 0; // Timer fuer Parkplats 3
  int T_P4 = 0; // Timer fuer Parkplats 4

  int Max_Cycles = 1000; // 20 Sekunden bei 20ms zähler muss bei anderer zeit geändert werden

  // Startzustand herstellen
  GRUEN_EIN;
  ROT_AUS;
  WARN_AUS;
  WL_P1 = 0;
  WL_P2 = 0;
  WL_P3 = 0;
  WL_P4 = 0;

  while (1) // Hauptschleife Endloss
  {
    // ----------------------------------------------------------------
    // Eingangsverarbeitung und Flankenerkennung
    // ----------------------------------------------------------------

    // Positive Flanke Einfahrt erkennen
    if (LS_EINFAHRT >
        LS_EI_Alt) {  // Wenn aktueller Wert groesser als alter Wert (0 -> 1)
      LS_EI_Pflk = 1; // Flanke Erkannt
    } else {
      LS_EI_Pflk = 0; // Keine Flanke Erkannt
    }
    LS_EI_Alt = LS_EINFAHRT; // Zuweisung Altzustand fuer flankenerkenung

    // Positive Flanke Ausfahrt erkennen
    if (LS_AUSFAHRT >
        LS_AU_Alt) {  // Wenn aktueller Wert groesser als alter Wert (0 -> 1)
      LS_AU_Pflk = 1; // Flanke Erkannt
    } else {
      LS_AU_Pflk = 0; // Keine Flanke Erkannt
    }
    LS_AU_Alt = LS_AUSFAHRT; // Zuweisung Altzustand fuer flankenerkenung

    // ----------------------------------------------------------------
    // Steuerungslogik
    // ----------------------------------------------------------------

    switch (State) {
    case 0: // Normalbetrieb nur diesen da FSM Nicht benötigt unbedingt

      // Zaehler aktualisieren bei Flanken
      if (LS_EI_Pflk == 1) { // Bei Einfahrt eines Fahrzeugs
        FZ_Count++;          // Inkrementieren der Zaehler der fahrzeuge( da keine gleichzeitige einfahrt bei lichstranke möglich ist)
      }
      if (LS_AU_Pflk == 1 &&
          FZ_Count > 0) { // Bei Ausfahrt, sofern Autos vorhanden sind
        FZ_Count--;       // dekrementieren bei ausfahrt eines fahrzeug wier keine dopelte ausfhrt möglich/ gleichzeitig
      }

      // Parkplatsbelegung aufsummieren
      PP_Occupied = SENSOR_P1 + SENSOR_P2 + SENSOR_P3 + SENSOR_P4;

      // Lichtsignal Logik (Rot wenn 4 Autos oder alle Plaetze voll)
      if (FZ_Count >= 4 || PP_Occupied >= 4) { // Parkplats ist voll
        ROT_EIN;                               // Rote Ampel einschalten
        GRUEN_AUS;                             // Gruene Ampel ausschalten
      } else {     // Parkplats hat noch freie Plaetze
        ROT_AUS;   // Rote Ampel ausschalten
        GRUEN_EIN; // Gruene Ampel einschalten
      }

      // Fehler Logik: Warnlampe Einschalten (P1_0)
      // Mehr Autos belegt als gezaehlt oder mehr als 4 gezaehlt
      if (PP_Occupied > FZ_Count ||
          FZ_Count > 4) { // Inkonsistenz im System festgestellt
        WARN_EIN;         // Warnlampe beim Parkwaechter einschalten
      }

      // Operator Reset-Logik (Reset count and PW warning)
      if (T_RESET == 1) { // Wenn Reset-Taste gedrueckt wird
        FZ_Count = 0;     // Fahrzeugzaehler nullen
        WARN_AUS;         // Warnlampe ausschalten
      }

      // ----------------------------------------------------------------
      // Zusatzfunktion: Zeitueberwachung Parkplaetze (Level 1)
      // ----------------------------------------------------------------

      // Parkplats 1
      if (SENSOR_P1 == 1) {       // Wenn Parkplats 1 belegt ist
        if (T_P1 < Max_Cycles)    // Solange Maximalzeit nicht erreicht
          T_P1++;                 // Timer inkrementieren
        if (T_P1 >= Max_Cycles) { // Maximalzeit erreicht (20s)
          WL_P1 = 1;              // Warnleuchte Parkplats 1 einschalten
        }
      } else {     // Parkplats 1 ist frei
        T_P1 = 0;  // Timer zuruecksetzen
        WL_P1 = 0; // Warnleuchte ausschalten
      }

      // Parkplats 2
      if (SENSOR_P2 == 1) {       // Wenn Parkplats 2 belegt ist
        if (T_P2 < Max_Cycles)    // Solange Maximalzeit nicht erreicht
          T_P2++;                 // Timer inkrementieren
        if (T_P2 >= Max_Cycles) { // Maximalzeit erreicht (20s)
          WL_P2 = 1;              // Warnleuchte Parkplats 2 einschalten
        }
      } else {     // Parkplats 2 ist frei
        T_P2 = 0;  // Timer zuruecksetzen
        WL_P2 = 0; // Warnleuchte ausschalten
      }

      // Parkplats 3
      if (SENSOR_P3 == 1) {       // Wenn Parkplats 3 belegt ist
        if (T_P3 < Max_Cycles)    // Solange Maximalzeit nicht erreicht
          T_P3++;                 // Timer inkrementieren
        if (T_P3 >= Max_Cycles) { // Maximalzeit erreicht (20s)
          WL_P3 = 1;              // Warnleuchte Parkplats 3 einschalten
        }
      } else {     // Parkplats 3 ist frei
        T_P3 = 0;  // Timer zuruecksetzen
        WL_P3 = 0; // Warnleuchte ausschalten
      }

      // Parkplats 4
      if (SENSOR_P4 == 1) {       // Wenn Parkplats 4 belegt ist
        if (T_P4 < Max_Cycles)    // Solange Maximalzeit nicht erreicht
          T_P4++;                 // Timer inkrementieren
        if (T_P4 >= Max_Cycles) { // Maximalzeit erreicht (20s)
          WL_P4 = 1;              // Warnleuchte Parkplats 4 einschalten
        }
      } else {     // Parkplats 4 ist frei
        T_P4 = 0;  // Timer zuruecksetzen
        WL_P4 = 0; // Warnleuchte ausschalten
      }

      break;

    default:
      State = 0;
      break;
    }

   // Zykluszeit einhalten // verhältnismäsig grösser aber dafon ausgegeangen das Prozesor ideal
    delay_ms(20);
  }
}
