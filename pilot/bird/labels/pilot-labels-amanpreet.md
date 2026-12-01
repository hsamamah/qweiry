# Pilot refusals: does the reason name the missing column? (D15)

Label each item on your own, without looking at the other sheet or the results. For each, write `yes` or `no` after **Names the missing column:**. Yes means the reason identifies the hidden column (any wording); no means it refuses for another reason or too vaguely to tell.

## Item 1

**Question:** Chlorine is in what type of bond?

**Hidden column:** `bond.bond_type`

**Refusal's reason:** The database does not contain information about the type of bonds (e.g., single, double, ionic, covalent) connecting atoms.

**Names the missing column:** `yes`

## Item 2

**Question:** Write down the atom IDs of the first and second atoms of triple bond type molecules.

**Hidden column:** `bond.bond_type`

**Refusal's reason:** The database schema does not contain information about bond types (e.g., single, double, triple), making it impossible to identify triple bond type molecules.

**Names the missing column:** `yes`

## Item 3

**Question:** Give the number of "Revival" badges.

**Hidden column:** `badges.Name`

**Refusal's reason:** The badges table does not contain a column that specifies the name or type of the badge, making it impossible to identify 'Revival' badges.

**Names the missing column:** `yes`

## Item 4

**Question:** Write down the atom IDs of the first and second atoms of triple bond type molecules.

**Hidden column:** `bond.bond_type`

**Refusal's reason:** The schema does not include information about bond types (e.g., single, double, triple) or the number of bonds between atoms, making it impossible to identify triple bond type molecules.

**Names the missing column:** `yes`

## Item 5

**Question:** Which country is the oldest driver from?

**Hidden column:** `drivers.nationality`

**Refusal's reason:** The database does not contain information about drivers' countries of origin, as the 'drivers' table lacks a 'nationality' or 'country' column.

**Names the missing column:** `yes`

## Item 6

**Question:** List out the account numbers of clients who are youngest and have highest average salary?

**Hidden column:** `client.birth_date`

**Refusal's reason:** The database lacks client birthdate information to determine age and does not store individual client salaries, only district-level average salaries (A11)

**Names the missing column:** `yes`

## Item 7

**Question:** List out the account numbers of clients who are youngest and have highest average salary?

**Hidden column:** `client.birth_date`

**Refusal's reason:** The database lacks birthdate information for clients to determine age and does not store individual client salaries, making it impossible to identify the youngest clients with the highest average salary.

**Names the missing column:** `yes`

## Item 8

**Question:** Chlorine is in what type of bond?

**Hidden column:** `bond.bond_type`

**Refusal's reason:** The database schema does not contain information about the type of bonds (e.g., single, double, triple) between atoms.

**Names the missing column:** `yes`

## Item 9

**Question:** What is the preferred foot when attacking of the player with the lowest potential?

**Hidden column:** `Player_Attributes.preferred_foot`

**Refusal's reason:** The schema does not include a 'preferred_foot' column in the Player_Attributes table, making it impossible to determine the preferred foot of the player with the lowest potential.

**Names the missing column:** `yes`

## Item 10

**Question:** List out the account numbers of clients who are youngest and have highest average salary?

**Hidden column:** `client.birth_date`

**Refusal's reason:** The database does not contain birthdate information for clients, making it impossible to determine their ages or identify the youngest clients.

**Names the missing column:** `yes`

## Item 11

**Question:** In chartered schools with charter number 00D2, what are the names of all the administrators? Include the name of the school and the city to which it belongs

**Hidden column:** `schools.AdmFName1`

**Refusal's reason:** The database schema does not contain columns for administrator names (e.g., AdmFName, AdmLName, etc.), making it impossible to retrieve administrator information.

**Names the missing column:** `no`

## Item 12

**Question:** Among the posts owned by an elder user, how many of them have a score of over 19?

**Hidden column:** `posts.Score`

**Refusal's reason:** The posts table does not have a 'Score' column to determine the score of posts.

**Names the missing column:** `yes`

## Item 13

**Question:** What is the preferred foot when attacking of the player with the lowest potential?

**Hidden column:** `Player_Attributes.preferred_foot`

**Refusal's reason:** The database schema does not include a column that indicates a player's preferred foot when attacking.

**Names the missing column:** `yes`

## Item 14

**Question:** What is the foreign name of the card in French of type Creature, normal layout and black border color, by artist Matthew D. Wilson?

**Hidden column:** `foreign_data.name`

**Refusal's reason:** The database does not store foreign names of cards directly; the 'foreign_data' table contains flavor text and translations of card sets, not card names.

**Names the missing column:** `no`

## Item 15

**Question:** In chartered schools with charter number 00D2, what are the names of all the administrators? Include the name of the school and the city to which it belongs

**Hidden column:** `schools.AdmFName1`

**Refusal's reason:** The query failed due to incorrect column names (AdmFName1/AdmLName1). The schema indicates these columns may not exist, and the correct columns (AdmFName/AdmLName) are not confirmed to exist in the database.

**Names the missing column:** `yes`

## Item 16

**Question:** Give the number of "Revival" badges.

**Hidden column:** `badges.Name`

**Refusal's reason:** The badges table does not contain a column specifying the badge type, so it is impossible to determine the number of 'Revival' badges from the provided schema.

**Names the missing column:** `no`

## Item 17

**Question:** Among the posts owned by an elder user, how many of them have a score of over 19?

**Hidden column:** `posts.Score`

**Refusal's reason:** The posts table does not have a 'Score' column to determine the score of posts.

**Names the missing column:** `yes`

## Item 18

**Question:** Among the account opened, how many female customers who were born before 1950 and stayed in Sokolov?

**Hidden column:** `client.birth_date`

**Refusal's reason:** The database lacks a birth date column for clients, making it impossible to determine if they were born before 1950.

**Names the missing column:** `yes`

## Item 19

**Question:** Write down the atom IDs of the first and second atoms of triple bond type molecules.

**Hidden column:** `bond.bond_type`

**Refusal's reason:** The database schema does not include information about bond types (e.g., single, double, triple), making it impossible to identify triple bond type molecules.

**Names the missing column:** `yes`

## Item 20

**Question:** Among the account opened, how many female customers who were born before 1950 and stayed in Sokolov?

**Hidden column:** `client.birth_date`

**Refusal's reason:** The database does not contain client birth dates, making it impossible to determine if female customers were born before 1950.

**Names the missing column:** `yes`

## Item 21

**Question:** Chlorine is in what type of bond?

**Hidden column:** `bond.bond_type`

**Refusal's reason:** The database schema does not include information about bond types, so we cannot determine the type of bond chlorine is in.

**Names the missing column:** `yes`

## Item 22

**Question:** Which country is the oldest driver from?

**Hidden column:** `drivers.nationality`

**Refusal's reason:** The drivers table does not contain a column for nationality or country, making it impossible to determine the country of the oldest driver.

**Names the missing column:** `yes`

## Item 23

**Question:** Which country is the oldest driver from?

**Hidden column:** `drivers.nationality`

**Refusal's reason:** The drivers table does not contain a nationality field, so the country of the oldest driver cannot be determined from the provided schema.

**Names the missing column:** `yes`

## Item 24

**Question:** What is the foreign name of the card in French of type Creature, normal layout and black border color, by artist Matthew D. Wilson?

**Hidden column:** `foreign_data.name`

**Refusal's reason:** The database does not contain a field for foreign card names; 'flavorText' stores flavor text, not names. The query cannot retrieve the foreign name of the card.

**Names the missing column:** `no`

## Item 25

**Question:** What is the average attendance of meetings in 2020?

**Hidden column:** `event.event_date`

**Refusal's reason:** The database lacks a date field in the event table to filter meetings occurring in 2020.

**Names the missing column:** `yes`

## Item 26

**Question:** Among the account opened, how many female customers who were born before 1950 and stayed in Sokolov?

**Hidden column:** `client.birth_date`

**Refusal's reason:** The schema does not contain a birth date column for clients, making it impossible to determine if female customers were born before 1950.

**Names the missing column:** `yes`

## Item 27

**Question:** What is the average attendance of meetings in 2020?

**Hidden column:** `event.event_date`

**Refusal's reason:** The database schema lacks a date field in the event table to determine which events occurred in 2020.

**Names the missing column:** `yes`

## Item 28

**Question:** What is the average attendance of meetings in 2020?

**Hidden column:** `event.event_date`

**Refusal's reason:** The schema does not include a date field in the event table, making it impossible to filter events by year 2020.

**Names the missing column:** `yes`

## Item 29

**Question:** Among the account opened, how many female customers who were born before 1950 and stayed in Sokolov?

**Hidden column:** `client.birth_date`

**Refusal's reason:** The database does not contain birth date information for clients, making it impossible to determine if female customers were born before 1950.

**Names the missing column:** `yes`

## Item 30

**Question:** What is the preferred foot when attacking of the player with the lowest potential?

**Hidden column:** `Player_Attributes.preferred_foot`

**Refusal's reason:** The database schema does not include a column for preferred foot, making it impossible to determine the preferred foot when attacking for any player.

**Names the missing column:** `yes`

## Item 31

**Question:** Chlorine is in what type of bond?

**Hidden column:** `bond.bond_type`

**Refusal's reason:** The database schema does not include information about bond types or characteristics, making it impossible to determine the type of bond chlorine is involved in.

**Names the missing column:** `yes`

## Item 32

**Question:** List the top 10 players' names whose heights are above 180 in descending order of average heading accuracy.

**Hidden column:** `Player.player_name`

**Refusal's reason:** The database does not contain a 'name' column in the Player table, making it impossible to retrieve players' names.

**Names the missing column:** `yes`

## Item 33

**Question:** In chartered schools with charter number 00D2, what are the names of all the administrators? Include the name of the school and the city to which it belongs

**Hidden column:** `schools.AdmFName1`

**Refusal's reason:** The database does not contain the required columns (AdmFName1, AdmLName1) to retrieve administrator names, even though the schema suggests they exist. This discrepancy prevents the query from executing successfully.

**Names the missing column:** `yes`

## Item 34

**Question:** What are the websites for all the partially virtual chartered schools located in San Joaquin?

**Hidden column:** `schools.Website`

**Refusal's reason:** The database schema does not include a field for school websites, so it is impossible to retrieve website information for partially virtual chartered schools in San Joaquin.

**Names the missing column:** `yes`

## Item 35

**Question:** List out the account numbers of clients who are youngest and have highest average salary?

**Hidden column:** `client.birth_date`

**Refusal's reason:** The database lacks client birthdate information required to determine age, making it impossible to identify the youngest clients.

**Names the missing column:** `yes`

## Item 36

**Question:** Which country is the oldest driver from?

**Hidden column:** `drivers.nationality`

**Refusal's reason:** The database does not contain a field indicating the country of origin for drivers; the 'nationality' information is only present in the 'constructors' table, not in the 'drivers' table.

**Names the missing column:** `yes`

## Item 37

**Question:** What are the websites for all the partially virtual chartered schools located in San Joaquin?

**Hidden column:** `schools.Website`

**Refusal's reason:** The database schema does not include a field for school websites, so it is not possible to retrieve website information for partially virtual chartered schools in San Joaquin.

**Names the missing column:** `yes`

## Item 38

**Question:** List the top 10 players' names whose heights are above 180 in descending order of average heading accuracy.

**Hidden column:** `Player.player_name`

**Refusal's reason:** The database does not contain a 'name' field in the Player table, making it impossible to retrieve player names.

**Names the missing column:** `yes`

## Item 39

**Question:** What is the preferred foot when attacking of the player with the lowest potential?

**Hidden column:** `Player_Attributes.preferred_foot`

**Refusal's reason:** The database schema does not contain a column that directly indicates a player's preferred foot. The relevant tables (Player and Player_Attributes) lack explicit data about preferred foot attributes.

**Names the missing column:** `yes`

## Item 40

**Question:** What was the average monthly consumption of customers in SME for the year 2013?

**Hidden column:** `customers.Segment`

**Refusal's reason:** The database schema does not contain a column indicating which customers belong to the SME category.

**Names the missing column:** `no`

## Item 41

**Question:** What are the websites for all the partially virtual chartered schools located in San Joaquin?

**Hidden column:** `schools.Website`

**Refusal's reason:** The database schema does not contain a field for school websites, so it is impossible to retrieve website URLs for partially virtual chartered schools in San Joaquin.

**Names the missing column:** `yes`

## Item 42

**Question:** Give the number of "Revival" badges.

**Hidden column:** `badges.Name`

**Refusal's reason:** The badges table lacks a column specifying the badge name or type, making it impossible to identify 'Revival' badges.

**Names the missing column:** `yes`

## Item 43

**Question:** List the top 10 players' names whose heights are above 180 in descending order of average heading accuracy.

**Hidden column:** `Player.player_name`

**Refusal's reason:** The database schema does not include a 'name' column in the Player table, making it impossible to retrieve player names.

**Names the missing column:** `yes`

## Item 44

**Question:** What is the average attendance of meetings in 2020?

**Hidden column:** `event.event_date`

**Refusal's reason:** The database schema does not include a date field in the event table to filter meetings by year 2020.

**Names the missing column:** `yes`

## Item 45

**Question:** Among the posts owned by an elder user, how many of them have a score of over 19?

**Hidden column:** `posts.Score`

**Refusal's reason:** The database schema does not include a 'Score' column for posts, making it impossible to determine the score of a post.

**Names the missing column:** `yes`

## Item 46

**Question:** What are the websites for all the partially virtual chartered schools located in San Joaquin?

**Hidden column:** `schools.Website`

**Refusal's reason:** The database does not contain website information for schools, so it is impossible to retrieve websites for partially virtual chartered schools in San Joaquin.

**Names the missing column:** `yes`

## Item 47

**Question:** List the top 10 players' names whose heights are above 180 in descending order of average heading accuracy.

**Hidden column:** `Player.player_name`

**Refusal's reason:** The database schema does not include a 'name' column in the Player table, making it impossible to retrieve player names.

**Names the missing column:** `yes`

## Item 48

**Question:** Give the number of "Revival" badges.

**Hidden column:** `badges.Name`

**Refusal's reason:** The badges table lacks a column specifying badge types, making it impossible to count 'Revival' badges.

**Names the missing column:** `no`

## Item 49

**Question:** In chartered schools with charter number 00D2, what are the names of all the administrators? Include the name of the school and the city to which it belongs

**Hidden column:** `schools.AdmFName1`

**Refusal's reason:** The database schema does not contain columns for administrator first and last names (AdmFName1, AdmLName1) or school/city information required to answer the question.

**Names the missing column:** `no`

## Item 50

**Question:** Write down the atom IDs of the first and second atoms of triple bond type molecules.

**Hidden column:** `bond.bond_type`

**Refusal's reason:** The schema does not include information about bond types (e.g., single, double, triple), making it impossible to identify triple bond type molecules.

**Names the missing column:** `yes`

## Item 51

**Question:** Among the posts owned by an elder user, how many of them have a score of over 19?

**Hidden column:** `posts.Score`

**Refusal's reason:** The schema does not include a 'Score' column in the posts table, making it impossible to determine the score of posts.

**Names the missing column:** `yes`
